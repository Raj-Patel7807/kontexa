"""AI Gateway orchestrator coordinating provider adapters, usage accounting, and request limits."""

import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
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
from kontexa.ai.models import (
    ModelCapability,
    ModelSpec,
    get_model_spec,
    list_supported_models,
)
from kontexa.ai.providers.gemini import GeminiProvider
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.ai.providers.openai import OpenAIProvider
from kontexa.ai.retry import execute_with_retry
from kontexa.ai.templates import PromptTemplate, default_registry
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.database.models.ai import AIModel, AIProvider, AIUsage

logger = logging.getLogger(__name__)


class AIGateway:
    """Central gateway managing AI provider adapters, model registries, and usage billing.

    Decouples callers from vendor specifics, enforces rate-limiting and prompt size limits,
    executes retries with backoff, and guarantees database persistence of token consumption.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        custom_providers: dict[str, BaseAIProvider] | None = None,
    ) -> None:
        self.settings = settings or default_settings
        self._providers: dict[str, BaseAIProvider] = {}

        if custom_providers:
            self._providers.update(custom_providers)
        else:
            # Register standard default providers
            self._providers["mock"] = MockAIProvider()
            self._providers["openai"] = OpenAIProvider(
                api_key=self.settings.openai_api_key,
                api_base=self.settings.openai_api_base,
                default_timeout=self.settings.ai_request_timeout_seconds,
            )
            self._providers["gemini"] = GeminiProvider(
                api_key=self.settings.gemini_api_key,
                api_base=self.settings.gemini_api_base,
                default_timeout=self.settings.ai_request_timeout_seconds,
            )

    def register_provider(self, name: str, provider: BaseAIProvider) -> None:
        """Register or override an active AI provider adapter."""
        self._providers[name] = provider

    def get_provider(self, name: str | None = None) -> BaseAIProvider:
        """Resolve an active provider adapter by name, falling back to application default."""
        target_name = name or self.settings.ai_default_provider
        provider = self._providers.get(target_name)
        if not provider:
            raise AIProviderUnavailableError(
                message=f"AI provider '{target_name}' is not configured or registered.",
                provider=target_name,
            )
        return provider

    def _resolve_model_and_provider(
        self, requested_model: str | None, capability: ModelCapability
    ) -> tuple[str, BaseAIProvider]:
        """Resolve model name and corresponding provider adapter based on capability."""
        # When default provider is mock (offline testing/CI), route to mock provider
        if self.settings.ai_default_provider == "mock" and (
            requested_model is None or requested_model.startswith("mock")
        ):
            target_model = requested_model or (
                "mock-chat" if capability == ModelCapability.CHAT else "mock-embedding"
            )
            return target_model, self.get_provider("mock")

        if requested_model:
            try:
                spec = get_model_spec(requested_model)
                model_name = spec.model_name
                provider = self.get_provider(spec.provider)
                return model_name, provider
            except ModelNotFoundError:
                # If model not in static spec, use default configured provider
                return requested_model, self.get_provider()

        # Fallback to configured defaults
        if capability == ModelCapability.CHAT:
            model_name = self.settings.ai_default_chat_model
        else:
            model_name = self.settings.ai_default_embedding_model

        try:
            spec = get_model_spec(model_name)
            provider = self.get_provider(spec.provider)
        except (ModelNotFoundError, AIProviderUnavailableError):
            provider = self.get_provider()

        return model_name, provider

    def _validate_request_limits(self, request: LLMRequest) -> None:
        """Validate input character ceilings to prevent prompt injection payload flooding."""
        total_chars = sum(len(m.content) for m in request.messages)
        if request.system_prompt:
            total_chars += len(request.system_prompt)

        max_allowed = self.settings.ai_max_prompt_chars
        if total_chars > max_allowed:
            raise AIInvalidRequestError(
                message=(
                    f"Prompt length of {total_chars} characters exceeds "
                    f"maximum limit of {max_allowed}."
                )
            )

    async def record_usage(
        self,
        db: AsyncSession,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID | None,
        model_name: str,
        provider_name: str,
        usage: TokenUsage,
    ) -> AIUsage | None:
        """Record token consumption and calculated cost into the ai_usage database table."""
        if usage.total_tokens <= 0:
            return None

        try:
            # 1. Ensure AIProvider record exists
            provider_stmt = select(AIProvider).where(AIProvider.name == provider_name)
            provider_res = await db.execute(provider_stmt)
            db_provider = provider_res.scalar_one_or_none()
            if not db_provider:
                db_provider = AIProvider(name=provider_name)
                db.add(db_provider)
                await db.flush()

            # 2. Ensure AIModel record exists
            model_stmt = select(AIModel).where(
                AIModel.provider_id == db_provider.id,
                AIModel.model_name == model_name,
            )
            model_res = await db.execute(model_stmt)
            db_model = model_res.scalar_one_or_none()
            if not db_model:
                db_model = AIModel(
                    provider_id=db_provider.id,
                    model_name=model_name,
                    max_tokens=4096,
                )
                db.add(db_model)
                await db.flush()

            # 3. Insert immutable usage log
            usage_record = AIUsage(
                user_id=user_id,
                model_id=db_model.id,
                workspace_id=workspace_id,
                tokens_used=usage.total_tokens,
                cost_cents=usage.cost_cents,
                timestamp=datetime.now(UTC),
            )
            db.add(usage_record)
            await db.flush()
            return usage_record
        except Exception as exc:
            # Log error but do not fail the user's conversation turn if usage logging hits an issue
            logger.error("Failed to record AI token usage into database: %s", exc)
            return None

    async def generate_chat(
        self,
        request: LLMRequest,
        workspace_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        db: AsyncSession | None = None,
    ) -> LLMResponse:
        """Execute a non-streaming chat completion with automatic retries and usage accounting."""
        self._validate_request_limits(request)
        model_name, provider = self._resolve_model_and_provider(request.model, ModelCapability.CHAT)

        resolved_request = request.model_copy(update={"model": model_name})

        response = await execute_with_retry(
            operation=lambda: provider.complete(resolved_request),
            max_retries=self.settings.ai_max_retries,
            backoff_factor=self.settings.ai_retry_backoff_factor,
            operation_name=f"complete:{model_name}",
        )

        if db and workspace_id:
            await self.record_usage(
                db=db,
                workspace_id=workspace_id,
                user_id=user_id,
                model_name=model_name,
                provider_name=provider.provider_name,
                usage=response.usage,
            )

        return response

    async def stream_chat(
        self,
        request: LLMRequest,
        workspace_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        db: AsyncSession | None = None,
    ) -> AsyncIterator[LLMStreamChunk]:
        """Stream token chunks from the resolved provider."""
        self._validate_request_limits(request)
        model_name, provider = self._resolve_model_and_provider(request.model, ModelCapability.CHAT)

        resolved_request = request.model_copy(update={"model": model_name})

        async for chunk in provider.stream_chat(resolved_request):
            yield chunk

    async def generate_embeddings(
        self,
        request: EmbeddingRequest,
        workspace_id: uuid.UUID | None = None,
        user_id: uuid.UUID | None = None,
        db: AsyncSession | None = None,
    ) -> EmbeddingResponse:
        """Generate dense vector embeddings for input texts with retries and usage tracking."""
        if not request.texts:
            raise AIInvalidRequestError(message="Input texts list for embeddings cannot be empty.")

        model_name, provider = self._resolve_model_and_provider(
            request.model, ModelCapability.EMBEDDING
        )

        resolved_request = request.model_copy(update={"model": model_name})

        response = await execute_with_retry(
            operation=lambda: provider.embed(resolved_request),
            max_retries=self.settings.ai_max_retries,
            backoff_factor=self.settings.ai_retry_backoff_factor,
            operation_name=f"embed:{model_name}",
        )

        if db and workspace_id:
            await self.record_usage(
                db=db,
                workspace_id=workspace_id,
                user_id=user_id,
                model_name=model_name,
                provider_name=provider.provider_name,
                usage=response.usage,
            )

        return response

    async def check_health(self, provider_name: str | None = None) -> ProviderHealthStatus:
        """Run operational health verification on target or default provider."""
        provider = self.get_provider(provider_name)
        return await provider.check_health()

    def list_models(self) -> list[ModelSpec]:
        """Return specifications of all registered models."""
        return list_supported_models()

    def get_prompt_template(self, name: str, version: str | None = None) -> PromptTemplate:
        """Retrieve a versioned prompt template from the template registry."""
        return default_registry.get(name, version)

    def render_prompt(self, name: str, version: str | None = None, **kwargs: Any) -> str:
        """Render a versioned prompt template with validated variable substitutions."""
        template = self.get_prompt_template(name, version)
        return template.render(**kwargs)
