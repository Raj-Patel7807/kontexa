"""Unit tests for AI Gateway, Mock provider, OpenAI adapter, retry logic, and model registry."""

import json
import math

import httpx
import pytest

from kontexa.ai.exceptions import (
    AIAuthenticationError,
    AIInvalidRequestError,
    AIProviderUnavailableError,
    AIRateLimitError,
    AITimeoutError,
    ModelNotFoundError,
    map_provider_error,
)
from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import (
    EmbeddingRequest,
    LLMMessage,
    LLMRequest,
)
from kontexa.ai.models import (
    ModelCapability,
    calculate_token_cost,
    get_model_spec,
    list_supported_models,
)
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.ai.providers.openai import OpenAIProvider
from kontexa.core.config import Settings

# ---------------------------------------------------------------------------
# 1. Model Registry and Pricing Tests
# ---------------------------------------------------------------------------


def test_model_registry_specs() -> None:
    """Verify registered foundational model specifications."""
    gpt4o = get_model_spec("gpt-4o")
    assert gpt4o.provider == "openai"
    assert gpt4o.capability == ModelCapability.CHAT
    assert gpt4o.context_window == 128000
    assert gpt4o.input_cost_per_million == 2.50
    assert gpt4o.output_cost_per_million == 10.00

    emb = get_model_spec("text-embedding-3-small")
    assert emb.capability == ModelCapability.EMBEDDING
    assert emb.embedding_dimensions == 1536

    mock_chat = get_model_spec("mock-chat")
    assert mock_chat.provider == "mock"


def test_model_registry_unknown_model_raises_not_found() -> None:
    """Requesting an unregistered model raises ModelNotFoundError."""
    with pytest.raises(ModelNotFoundError):
        get_model_spec("unsupported-super-ai")


def test_calculate_token_cost_normalization() -> None:
    """Test cost calculation in USD and integer cents."""
    # 1,000,000 prompt tokens + 1,000,000 completion tokens on gpt-4o-mini
    # (1M * $0.15) + (1M * $0.60) = $0.75 -> 75 cents
    cost_usd, cost_cents = calculate_token_cost("gpt-4o-mini", 1_000_000, 1_000_000)
    assert cost_usd == 0.75
    assert cost_cents == 75

    # Small query: 1,000 prompt tokens + 500 completion tokens on gpt-4o
    # (0.001 * 2.5) + (0.0005 * 10.0) = 0.0025 + 0.005 = 0.0075 -> 1 cent
    cost_usd, cost_cents = calculate_token_cost("gpt-4o", 1_000, 500)
    assert cost_usd == 0.0075
    assert cost_cents == 1

    # Mock model is free
    cost_usd, cost_cents = calculate_token_cost("mock-chat", 5000, 5000)
    assert cost_usd == 0.0
    assert cost_cents == 0


def test_list_supported_models_filtering() -> None:
    """Verify list_supported_models capability filtering."""
    all_models = list_supported_models()
    chat_models = list_supported_models(ModelCapability.CHAT)
    embedding_models = list_supported_models(ModelCapability.EMBEDDING)

    assert len(all_models) >= 5
    assert all(m.capability == ModelCapability.CHAT for m in chat_models)
    assert all(m.capability == ModelCapability.EMBEDDING for m in embedding_models)


# ---------------------------------------------------------------------------
# 2. Mock AI Provider Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mock_provider_completion() -> None:
    """Mock provider returns deterministic completion with token accounting."""
    provider = MockAIProvider()
    request = LLMRequest(
        messages=[LLMMessage(role="user", content="Hello Kontexa")],
        system_prompt="Be helpful",
    )

    response = await provider.complete(request)
    assert response.provider == "mock"
    assert "Processed 1 messages" in response.content
    assert "Hello Kontexa" in response.content
    assert response.usage.prompt_tokens > 0
    assert response.usage.completion_tokens > 0
    assert response.finish_reason == "stop"


@pytest.mark.asyncio
async def test_mock_provider_canned_response() -> None:
    """Mock provider returns canned response when configured."""
    provider = MockAIProvider()
    provider.set_canned_response("Custom canned architecture review.")

    request = LLMRequest(messages=[LLMMessage(role="user", content="Review code")])
    response = await provider.complete(request)
    assert response.content == "Custom canned architecture review."


@pytest.mark.asyncio
async def test_mock_provider_stream_chat() -> None:
    """Mock provider streams token chunks accurately."""
    provider = MockAIProvider()
    provider.set_canned_stream_chunks(["FastAPI ", "async ", "architecture"])

    request = LLMRequest(messages=[LLMMessage(role="user", content="Tech stack")])
    chunks = [chunk async for chunk in provider.stream_chat(request)]

    assert len(chunks) == 3
    assert "".join(c.delta for c in chunks) == "FastAPI async architecture"
    assert chunks[-1].finish_reason == "stop"


@pytest.mark.asyncio
async def test_mock_provider_embeddings_unit_length() -> None:
    """Mock provider generates 1536-dimensional unit vectors."""
    provider = MockAIProvider()
    request = EmbeddingRequest(texts=["Search indexing query", "Database schema"])

    response = await provider.embed(request)
    assert len(response.embeddings) == 2
    assert response.dimensions == 1536
    assert len(response.embeddings[0]) == 1536

    # Verify unit length (L2 norm is approximately 1.0)
    norm = math.sqrt(sum(x * x for x in response.embeddings[0]))
    assert pytest.approx(norm, rel=1e-3) == 1.0


@pytest.mark.asyncio
async def test_mock_provider_health_check() -> None:
    """Mock provider reports operational health status."""
    provider = MockAIProvider()
    status = await provider.check_health()
    assert status.is_healthy is True
    assert status.provider == "mock"


# ---------------------------------------------------------------------------
# 3. AI Gateway Orchestration & Limits Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_ai_gateway_enforces_max_prompt_chars() -> None:
    """Gateway rejects requests exceeding configured character limit."""
    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        ai_max_prompt_chars=50,
        ai_default_provider="mock",
    )
    gateway = AIGateway(settings=settings)

    huge_message = "A" * 100
    request = LLMRequest(messages=[LLMMessage(role="user", content=huge_message)])

    with pytest.raises(AIInvalidRequestError) as exc_info:
        await gateway.generate_chat(request)

    assert "the limit is 50" in str(exc_info.value)


@pytest.mark.asyncio
async def test_ai_gateway_retry_on_transient_error() -> None:
    """Gateway automatically retries transient errors and succeeds upon retry."""
    mock_provider = MockAIProvider()
    # Inject a retryable error on the first call
    mock_provider.simulate_error(AIRateLimitError("Simulated rate limit"))

    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        ai_default_provider="mock",
        ai_max_retries=2,
        ai_retry_backoff_factor=1.0,
    )
    gateway = AIGateway(settings=settings, custom_providers={"mock": mock_provider})

    request = LLMRequest(messages=[LLMMessage(role="user", content="Retry me")])
    response = await gateway.generate_chat(request)
    assert response is not None
    # Called twice: 1 failure + 1 retry success
    assert mock_provider.call_count == 2


@pytest.mark.asyncio
async def test_ai_gateway_fails_fast_on_non_retryable_error() -> None:
    """Gateway does not retry non-retryable authentication errors."""
    mock_provider = MockAIProvider()
    mock_provider.simulate_error(AIAuthenticationError("Invalid API token"))

    settings = Settings(
        database_url="postgresql+asyncpg://user:pass@localhost/db",
        ai_default_provider="mock",
        ai_max_retries=3,
    )
    gateway = AIGateway(settings=settings, custom_providers={"mock": mock_provider})

    request = LLMRequest(messages=[LLMMessage(role="user", content="Will fail fast")])
    with pytest.raises(AIAuthenticationError):
        await gateway.generate_chat(request)

    # Failed immediately on attempt 1 without wasteful retries
    assert mock_provider.call_count == 1


# ---------------------------------------------------------------------------
# 4. OpenAI Provider Adapter Tests (with Mocked HTTP Transport)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_openai_adapter_completion_success() -> None:
    """OpenAI provider formats wire payload and parses completion response."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == "Bearer sk-test-key-12345"
        payload = json.loads(request.content)
        assert payload["model"] == "gpt-4o-mini"
        assert len(payload["messages"]) == 2

        response_data = {
            "choices": [
                {
                    "message": {"role": "assistant", "content": "FastAPI is modular."},
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 20,
                "completion_tokens": 10,
                "total_tokens": 30,
            },
        }
        return httpx.Response(200, json=response_data)

    transport = httpx.MockTransport(mock_handler)
    client = httpx.AsyncClient(transport=transport)

    provider = OpenAIProvider(
        api_key="sk-test-key-12345",
        http_client=client,
    )

    req = LLMRequest(
        messages=[LLMMessage(role="user", content="What is FastAPI?")],
        system_prompt="Be concise",
        model="gpt-4o-mini",
    )

    response = await provider.complete(req)
    assert response.content == "FastAPI is modular."
    assert response.usage.prompt_tokens == 20
    assert response.usage.completion_tokens == 10
    assert response.usage.total_tokens == 30
    assert response.provider == "openai"


@pytest.mark.asyncio
async def test_openai_adapter_embeddings_success() -> None:
    """OpenAI provider parses dense embedding response from wire payload."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["model"] == "text-embedding-3-small"
        assert payload["input"] == ["Sample text"]

        response_data = {
            "data": [{"embedding": [0.1, 0.2, 0.3], "index": 0}],
            "usage": {"prompt_tokens": 5, "total_tokens": 5},
        }
        return httpx.Response(200, json=response_data)

    transport = httpx.MockTransport(mock_handler)
    client = httpx.AsyncClient(transport=transport)

    provider = OpenAIProvider(
        api_key="sk-test-key-12345",
        http_client=client,
    )

    req = EmbeddingRequest(texts=["Sample text"], model="text-embedding-3-small")
    response = await provider.embed(req)
    assert len(response.embeddings) == 1
    assert response.embeddings[0] == [0.1, 0.2, 0.3]
    assert response.dimensions == 3


@pytest.mark.asyncio
async def test_openai_adapter_error_mapping() -> None:
    """OpenAI provider maps HTTP 401, 429, and 503 to safe domain exceptions."""

    def mock_401_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Invalid API key provided"}})

    transport_401 = httpx.MockTransport(mock_401_handler)
    client_401 = httpx.AsyncClient(transport=transport_401)
    provider_401 = OpenAIProvider(api_key="bad-key", http_client=client_401)

    req = LLMRequest(messages=[LLMMessage(role="user", content="Ping")])
    with pytest.raises(AIAuthenticationError) as exc_info:
        await provider_401.complete(req)

    # Verify secrets are NOT exposed in user-facing message
    assert "bad-key" not in str(exc_info.value)
    assert "authentication failed" in exc_info.value.safe_message.lower()


# ---------------------------------------------------------------------------
# 5. Generic Error Mapping Function Tests
# ---------------------------------------------------------------------------


def test_map_provider_error_sanitization() -> None:
    """map_provider_error converts standard HTTP and network errors into safe messages."""
    # HTTP 429 Rate limit
    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    res_429 = httpx.Response(429, request=req)
    http_err_429 = httpx.HTTPStatusError("Too Many Requests", request=req, response=res_429)

    mapped_429 = map_provider_error(http_err_429, provider="openai")
    assert isinstance(mapped_429, AIRateLimitError)
    assert mapped_429.retryable is True
    assert "limit" in mapped_429.safe_message.lower()

    # Timeout
    timeout_err = httpx.ReadTimeout("Read timed out after 30s", request=req)
    mapped_timeout = map_provider_error(timeout_err, provider="openai")
    assert isinstance(mapped_timeout, AITimeoutError)
    assert mapped_timeout.retryable is True

    # Upstream 503
    res_503 = httpx.Response(503, request=req)
    http_err_503 = httpx.HTTPStatusError("Service Unavailable", request=req, response=res_503)
    mapped_503 = map_provider_error(http_err_503, provider="openai")
    assert isinstance(mapped_503, AIProviderUnavailableError)
    assert mapped_503.retryable is True


def test_rate_limit_delays_are_read_from_headers_and_gemini_bodies() -> None:
    from kontexa.ai.exceptions import AIRateLimitError, provider_error_from_status, retry_after

    assert retry_after("", {"retry-after": "7"}) == 7.0
    assert retry_after('{"details":[{"retryDelay": "37s"}]}') == 37.0
    assert retry_after("busy", {"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"}) is None
    error = provider_error_from_status(429, '{"retryDelay":"2.5s"}', "gemini")
    assert isinstance(error, AIRateLimitError) and error.retry_after_seconds == 2.5


def test_embedding_requests_are_limited_by_count_and_size() -> None:
    import uuid

    from kontexa.repositories.indexer import EMBED_BATCH_CHARS, _batches, _rate_limit_delay

    rows = [(uuid.uuid4(), "x" * 10) for _ in range(5)]
    assert [len(b.ids) for b in _batches(rows, 2)] == [2, 2, 1]
    large = [(uuid.uuid4(), "y" * (EMBED_BATCH_CHARS // 2 + 1)) for _ in range(3)]
    assert [len(b.ids) for b in _batches(large, 100)] == [1, 1, 1]

    from kontexa.ai.exceptions import AIRateLimitError

    hinted = AIRateLimitError("x", provider="p", retry_after_seconds=12)
    assert _rate_limit_delay([hinted], 1) == 12
    assert _rate_limit_delay([AIRateLimitError("x", provider="p")], 2) == 10
    assert _rate_limit_delay([AIRateLimitError("x", provider="p")], 9) == 60
