"""Provider-independent entry point for model calls: routing, limits, retries and accounting."""

import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.exceptions import (
    AIInvalidRequestError,
    AIProviderUnavailableError,
    ModelNotFoundError,
)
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
from kontexa.ai.models import ModelCapability, get_model_spec
from kontexa.ai.providers.gemini import GeminiProvider
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.ai.providers.openai import OpenAIProvider
from kontexa.ai.retry import execute_with_retry
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.metrics import metrics_registry
from kontexa.database.models.ai import AIUsage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UsageContext:
    """Where the tokens of a call are charged. The caller's transaction stores the row."""

    db: AsyncSession
    workspace_id: uuid.UUID
    user_id: uuid.UUID | None
    purpose: str


class AIGateway:
    """Routes requests to the configured provider so callers never touch a vendor API."""

    def __init__(
        self,
        settings: Settings | None = None,
        custom_providers: dict[str, BaseAIProvider] | None = None,
    ) -> None:
        self.settings = settings or default_settings
        self._providers: dict[str, BaseAIProvider] = custom_providers or {
            "mock": MockAIProvider(),
            "openai": OpenAIProvider(
                api_key=self.settings.openai_api_key,
                api_base=self.settings.openai_api_base,
                default_timeout=self.settings.ai_request_timeout_seconds,
            ),
            "gemini": GeminiProvider(
                api_key=self.settings.gemini_api_key,
                api_base=self.settings.gemini_api_base,
                default_timeout=self.settings.ai_request_timeout_seconds,
            ),
        }

    def get_provider(self, name: str | None = None) -> BaseAIProvider:
        """Return a provider by name, or the configured default."""
        target = name or self.settings.ai_default_provider
        provider = self._providers.get(target)
        if provider is None:
            raise AIProviderUnavailableError(
                message=f"AI provider '{target}' is not configured.", provider=target
            )
        return provider

    def _resolve(
        self, model: str | None, capability: ModelCapability
    ) -> tuple[str, BaseAIProvider]:
        """Pick the model and the provider that serves it."""
        is_chat = capability == ModelCapability.CHAT
        if self.settings.ai_default_provider == "mock":
            return model or ("mock-chat" if is_chat else "mock-embedding"), self.get_provider()
        name = model or (
            self.settings.ai_default_chat_model
            if is_chat
            else self.settings.ai_default_embedding_model
        )
        try:
            return name, self.get_provider(get_model_spec(name).provider)
        except (ModelNotFoundError, AIProviderUnavailableError):
            # Models missing from the registry (OpenAI-compatible hosts) use the default provider.
            return name, self.get_provider()

    @property
    def embedding_model(self) -> str:
        """The embedding model in use; vectors of different models are not comparable."""
        return self._resolve(None, ModelCapability.EMBEDDING)[0]

    @property
    def embedding_batch_size(self) -> int:
        """Most texts the embedding provider accepts in one request."""
        return self._resolve(None, ModelCapability.EMBEDDING)[1].max_embedding_batch

    def _check_size(self, request: LLMRequest) -> None:
        size = len(request.system_prompt or "") + sum(len(m.content) for m in request.messages)
        if size > self.settings.ai_max_prompt_chars:
            raise AIInvalidRequestError(
                message=(
                    f"The request needs {size} characters of context; the limit is "
                    f"{self.settings.ai_max_prompt_chars}."
                )
            )

    def _record(
        self, usage: UsageContext | None, provider: str, model: str, tokens: TokenUsage
    ) -> None:
        metrics_registry.inc("ai_requests_total", {"provider": provider, "model": model})
        metrics_registry.inc("ai_tokens_total", {"model": model}, tokens.total_tokens)
        if usage is None or tokens.total_tokens == 0:
            return
        usage.db.add(
            AIUsage(
                workspace_id=usage.workspace_id,
                user_id=usage.user_id,
                purpose=usage.purpose,
                provider=provider,
                model=model,
                prompt_tokens=tokens.prompt_tokens,
                completion_tokens=tokens.completion_tokens,
                cost_usd=tokens.cost_usd,
            )
        )

    async def generate_chat(
        self, request: LLMRequest, usage: UsageContext | None = None
    ) -> LLMResponse:
        """Run one completion, retrying transient provider failures."""
        self._check_size(request)
        model, provider = self._resolve(request.model, ModelCapability.CHAT)
        resolved = request.model_copy(update={"model": model})
        response = await execute_with_retry(
            operation=lambda: provider.complete(resolved),
            max_retries=self.settings.ai_max_retries,
            backoff_factor=self.settings.ai_retry_backoff_factor,
            operation_name=f"complete:{model}",
        )
        self._record(usage, provider.provider_name, model, response.usage)
        return response

    async def stream_chat(
        self, request: LLMRequest, usage: UsageContext | None = None
    ) -> AsyncIterator[LLMStreamChunk]:
        """Stream a completion. Not retried, because text may already have been shown."""
        self._check_size(request)
        model, provider = self._resolve(request.model, ModelCapability.CHAT)
        async for chunk in provider.stream_chat(request.model_copy(update={"model": model})):
            if chunk.usage is not None:
                self._record(usage, provider.provider_name, model, chunk.usage)
            yield chunk

    async def generate_embeddings(
        self, texts: list[str], usage: UsageContext | None = None
    ) -> EmbeddingResponse:
        """Embed texts in one provider call, retrying transient failures."""
        model, provider = self._resolve(None, ModelCapability.EMBEDDING)
        request = EmbeddingRequest(texts=texts, model=model)
        response = await execute_with_retry(
            operation=lambda: provider.embed(request),
            max_retries=self.settings.ai_max_retries,
            backoff_factor=self.settings.ai_retry_backoff_factor,
            operation_name=f"embed:{model}",
        )
        self._record(usage, provider.provider_name, model, response.usage)
        return response

    async def check_health(self) -> ProviderHealthStatus:
        """Check that the default provider is reachable and accepts the credentials."""
        return await self.get_provider().check_health()
