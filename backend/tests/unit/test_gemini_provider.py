"""Unit tests for Google Gemini AI provider adapter, gateway registration, and config."""

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from kontexa.ai.exceptions import AIAuthenticationError
from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import EmbeddingRequest, LLMMessage, LLMRequest
from kontexa.ai.models import get_model_spec
from kontexa.ai.providers.gemini import GeminiProvider
from kontexa.core.config import Settings


class TestGeminiProvider:
    """Verify GeminiProvider registration, completion, streaming, embeddings, and auth."""

    def test_gateway_registers_gemini_without_openai_key(self) -> None:
        s = Settings(
            _env_file=None,
            app_env="test",
            ai_default_provider="gemini",
            gemini_api_key="test-gemini-key",
            openai_api_key=None,
        )
        gateway = AIGateway(settings=s)
        assert "gemini" in gateway._providers
        assert isinstance(gateway._providers["gemini"], GeminiProvider)
        assert get_model_spec("gemini-3.6-flash").provider == "gemini"
        assert get_model_spec("gemini-embedding-2").embedding_dimensions == 1536
        # Gemini selected: the defaults must be Gemini models, not the OpenAI ids.
        assert s.ai_default_chat_model == "gemini-3.6-flash"
        assert s.ai_default_embedding_model == "gemini-embedding-2"

    def test_production_requires_gemini_key_when_gemini_selected(self) -> None:
        with pytest.raises(ValueError, match="GEMINI_API_KEY"):
            Settings(
                _env_file=None,
                app_env="production",
                debug=False,
                database_ssl_mode="require",
                database_url="postgresql+asyncpg://user:pass@remote.db:5432/prod?ssl=require",
                cors_origins=["https://app.kontexa.app"],
                csrf_secret="prod-secure-csrf-secret-value-123456",
                connector_encryption_key="prod-secure-encryption-key-32bytes!",
                github_webhook_secret="prod-webhook-secret-value-1234567890",
                ai_default_provider="gemini",
                gemini_api_key=None,
            )

    @pytest.mark.asyncio
    async def test_missing_api_key_raises_authentication_error(self) -> None:
        provider = GeminiProvider(api_key=None)
        req = LLMRequest(
            messages=[LLMMessage(role="user", content="Hello")],
            model="gemini-3.6-flash",
        )
        with pytest.raises(AIAuthenticationError):
            await provider.complete(req)

        health = await provider.check_health()
        assert health.is_healthy is False

    @pytest.mark.asyncio
    async def test_complete_parses_gemini_response(self) -> None:
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "candidates": [
                {
                    "content": {"parts": [{"text": "Hello from Gemini!"}]},
                    "finishReason": "STOP",
                }
            ],
            "usageMetadata": {
                "promptTokenCount": 10,
                "candidatesTokenCount": 5,
                "totalTokenCount": 15,
            },
        }
        mock_client = MagicMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(return_value=mock_resp)

        provider = GeminiProvider(api_key="test-key", http_client=mock_client)
        res = await provider.complete(
            LLMRequest(
                messages=[
                    LLMMessage(role="system", content="Be concise."),
                    LLMMessage(role="user", content="Hi"),
                ],
                model="gemini-3.6-flash",
            )
        )
        assert res.content == "Hello from Gemini!"
        assert res.provider == "gemini"
        assert res.usage.total_tokens == 15

    @pytest.mark.asyncio
    async def test_embed_parses_gemini_batch_embeddings(self) -> None:
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "embeddings": [{"values": [3.0, 4.0] + [0.0] * 1534}, {"values": [1.0] * 1536}]
        }
        mock_client = MagicMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(return_value=mock_resp)

        provider = GeminiProvider(api_key="test-key", http_client=mock_client)
        res = await provider.embed(
            EmbeddingRequest(texts=["alpha", "beta"], model="gemini-embedding-2")
        )
        assert res.provider == "gemini"
        assert res.dimensions == 1536
        assert res.embeddings[0][:2] == [0.6, 0.8]  # normalised to unit length
        sent = mock_client.post.call_args.kwargs["json"]["requests"]
        assert {r["outputDimensionality"] for r in sent} == {1536}

    @pytest.mark.asyncio
    async def test_embedding_size_must_match_the_vector_column(self) -> None:
        from kontexa.ai.exceptions import AIProviderError
        from kontexa.ai.providers.gemini import EMBEDDING_DIMENSIONS
        from kontexa.database.models.repositories import EMBEDDING_DIMENSION

        assert EMBEDDING_DIMENSIONS == EMBEDDING_DIMENSION
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"embeddings": [{"values": [0.1] * 768}]}
        mock_client = MagicMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(return_value=mock_resp)
        provider = GeminiProvider(api_key="test-key", http_client=mock_client)
        with pytest.raises(AIProviderError):
            await provider.embed(EmbeddingRequest(texts=["a"]))

    def test_explicit_model_settings_are_kept(self) -> None:
        s = Settings(
            _env_file=None,
            app_env="test",
            ai_default_provider="gemini",
            ai_default_chat_model="gemini-3.8-flash",
        )
        assert s.ai_default_chat_model == "gemini-3.8-flash"
        assert s.ai_default_embedding_model == "gemini-embedding-2"


class TestGeminiCredentialHandling:
    """The API key travels in a header and malformed replies become provider errors."""

    @pytest.mark.asyncio
    async def test_api_key_is_sent_as_header_not_in_url(self) -> None:
        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"candidates": [], "usageMetadata": {}}
        mock_client = MagicMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(return_value=mock_resp)

        provider = GeminiProvider(
            api_key="AIzaSecretKey1234567890abcdefghij", http_client=mock_client
        )
        await provider.complete(LLMRequest(messages=[LLMMessage(role="user", content="Hi")]))

        url = mock_client.post.call_args.args[0]
        assert "AIzaSecretKey" not in url and "key=" not in url
        assert mock_client.post.call_args.kwargs["headers"] == {
            "x-goog-api-key": "AIzaSecretKey1234567890abcdefghij"
        }

    @pytest.mark.asyncio
    async def test_malformed_json_raises_provider_error(self) -> None:
        from kontexa.ai.exceptions import AIProviderError

        mock_resp = MagicMock(spec=httpx.Response)
        mock_resp.status_code = 200
        mock_resp.json.side_effect = ValueError("Expecting value")
        mock_client = MagicMock(spec=httpx.AsyncClient)
        mock_client.post = AsyncMock(return_value=mock_resp)

        provider = GeminiProvider(api_key="test-key", http_client=mock_client)
        with pytest.raises(AIProviderError):
            await provider.complete(LLMRequest(messages=[LLMMessage(role="user", content="Hi")]))
