"""Deterministic Mock AI provider implementation for offline testing and continuous integration."""

import hashlib
import math
import re
from collections.abc import AsyncIterator

from kontexa.ai.exceptions import AIProviderError
from kontexa.ai.interfaces import (
    BaseAIProvider,
    EmbeddingRequest,
    EmbeddingResponse,
    LLMRequest,
    LLMResponse,
    LLMStreamChunk,
    ProviderHealthStatus,
    TokenUsage,
)
from kontexa.ai.models import calculate_token_cost

NOT_CONFIGURED = (
    "No AI provider is configured. Set AI_DEFAULT_PROVIDER and its API key to use this."
)


def _word_vector(text: str, dimensions: int) -> list[float]:
    vector = [0.0] * dimensions
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        digest = hashlib.sha256(word.encode()).hexdigest()
        vector[int(digest, 16) % dimensions] += 1.0
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0:
        return [1.0, *vector[1:]]  # a zero vector has no cosine distance
    return [round(v / norm, 6) for v in vector]


class MockAIProvider(BaseAIProvider):
    """In-memory mock AI provider designed for zero-credential testing and local CI."""

    max_embedding_batch = 256

    def __init__(self) -> None:
        self._canned_response: str | None = None
        self._canned_stream_chunks: list[str] | None = None
        self._simulated_error: Exception | None = None
        self.call_count: int = 0
        self.last_chat_request: LLMRequest | None = None
        self.last_embedding_request: EmbeddingRequest | None = None

    @property
    def provider_name(self) -> str:
        """Provider identifier."""
        return "mock"

    def set_canned_response(self, text: str) -> None:
        """Configure a static text response for subsequent complete() calls."""
        self._canned_response = text

    def set_canned_stream_chunks(self, chunks: list[str]) -> None:
        """Configure discrete chunks yielded during stream_chat() invocations."""
        self._canned_stream_chunks = chunks

    def simulate_error(self, error: Exception | None) -> None:
        """Inject a transient or fatal exception to test error handling and retry loops."""
        self._simulated_error = error

    def reset(self) -> None:
        """Clear test state, counters, and canned values."""
        self._canned_response = None
        self._canned_stream_chunks = None
        self._simulated_error = None
        self.call_count = 0
        self.last_chat_request = None
        self.last_embedding_request = None

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Return a deterministic completion without network access."""
        self.call_count += 1
        self.last_chat_request = request

        if self._simulated_error is not None:
            err = self._simulated_error
            self._simulated_error = None  # Clear so retries can succeed if desired
            raise err

        model_name = request.model or "mock-chat"

        # Extract last user message for contextual echoing
        last_message_content = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                last_message_content = msg.content
                break

        if self._canned_response is not None:
            content = self._canned_response
        elif request.json_output:
            # Never invent analysis results or plans.
            raise AIProviderError(
                message="Structured output needs a real model",
                provider=self.provider_name,
                code="AI_NOT_CONFIGURED",
                safe_message=NOT_CONFIGURED,
            )
        else:
            content = (
                f"[MockAI Response] Processed {len(request.messages)} messages. "
                f"Echo: '{last_message_content}'"
            )

        prompt_tokens = sum(len(m.content.split()) for m in request.messages) + (
            len(request.system_prompt.split()) if request.system_prompt else 0
        )
        completion_tokens = len(content.split())
        total_tokens = prompt_tokens + completion_tokens
        cost_usd, cost_cents = calculate_token_cost(model_name, prompt_tokens, completion_tokens)

        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            cost_cents=cost_cents,
        )

        return LLMResponse(
            content=content,
            model=model_name,
            provider=self.provider_name,
            usage=usage,
            finish_reason="stop",
            latency_ms=1.5,
        )

    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Yield deterministic tokens in simulated stream deltas."""
        self.call_count += 1
        self.last_chat_request = request

        if self._simulated_error is not None:
            err = self._simulated_error
            self._simulated_error = None
            raise err

        model_name = request.model or "mock-chat"

        if self._canned_stream_chunks is not None:
            chunks = self._canned_stream_chunks
        else:
            response_text = self._canned_response or NOT_CONFIGURED
            chunks = [f"{word} " for word in response_text.split()]

        for i, chunk in enumerate(chunks):
            is_last = i == len(chunks) - 1
            yield LLMStreamChunk(
                delta=chunk,
                model=model_name,
                finish_reason="stop" if is_last else None,
            )

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Embed text by its words, so that texts sharing words are similar."""
        self.call_count += 1
        self.last_embedding_request = request

        if self._simulated_error is not None:
            err = self._simulated_error
            self._simulated_error = None
            raise err

        model_name = request.model or "mock-embedding"
        dimensions = request.dimensions or 1536

        embeddings: list[list[float]] = []
        for text in request.texts:
            embeddings.append(_word_vector(text, dimensions))

        prompt_tokens = sum(len(t.split()) for t in request.texts)
        cost_usd, cost_cents = calculate_token_cost(model_name, prompt_tokens, 0)

        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=0,
            total_tokens=prompt_tokens,
            cost_usd=cost_usd,
            cost_cents=cost_cents,
        )

        return EmbeddingResponse(
            embeddings=embeddings,
            model=model_name,
            provider=self.provider_name,
            dimensions=dimensions,
            usage=usage,
            latency_ms=2.0,
        )

    async def check_health(self) -> ProviderHealthStatus:
        """Return operational health status for mock provider."""
        return ProviderHealthStatus(
            provider=self.provider_name,
            is_healthy=True,
            latency_ms=0.5,
            message="Mock AI provider is fully operational in offline mode.",
        )
