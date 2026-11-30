"""Domain contracts, dataclasses, and abstract interfaces for AI provider adapters.

Decouples internal application domains (chat, embeddings, agents) from external
vendor SDKs (OpenAI, Anthropic, Gemini, or Mock). All data structures are strictly
typed with Pydantic for validation and serialization integrity.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    """Canonical participant role designations in conversation turns."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class LLMMessage(BaseModel):
    """Normalized conversational turn representation."""

    model_config = ConfigDict(frozen=True)

    role: str = Field(description="Role identifier (system, user, assistant)")
    content: str = Field(description="Raw message text content")
    name: str | None = Field(default=None, description="Optional entity or tool name identifier")


class TokenUsage(BaseModel):
    """Normalized token accounting and financial cost model across providers."""

    model_config = ConfigDict(frozen=True)

    prompt_tokens: int = Field(default=0, ge=0, description="Tokens consumed by the input prompt")
    completion_tokens: int = Field(
        default=0, ge=0, description="Tokens generated in the model completion"
    )
    total_tokens: int = Field(default=0, ge=0, description="Total aggregated token consumption")
    cost_usd: float = Field(
        default=0.0, ge=0.0, description="Calculated cost in USD with micro-cent precision"
    )
    cost_cents: int = Field(
        default=0, ge=0, description="Calculated cost rounded to integer cents for billing"
    )


class LLMRequest(BaseModel):
    """Standardized input request for chat completions across all AI providers."""

    model_config = ConfigDict(frozen=True)

    messages: list[LLMMessage] = Field(description="Ordered list of conversation messages")
    system_prompt: str | None = Field(
        default=None, description="Optional overriding system instruction"
    )
    model: str | None = Field(
        default=None, description="Target model identifier (falls back to provider default)"
    )
    temperature: float = Field(
        default=0.2, ge=0.0, le=2.0, description="Sampling temperature for output randomness"
    )
    max_tokens: int = Field(default=4096, gt=0, description="Upper bound on generation tokens")
    timeout_seconds: float | None = Field(
        default=None, gt=0, description="Per-request timeout overriding gateway default"
    )
    stream: bool = Field(
        default=False, description="Flag indicating if streaming chunk response is requested"
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Audit and correlation metadata for tracking"
    )


class LLMResponse(BaseModel):
    """Unified completion payload returned by any underlying AI provider adapter."""

    model_config = ConfigDict(frozen=True)

    content: str = Field(description="Full generated text response")
    model: str = Field(description="Resolved model identifier utilized for generation")
    provider: str = Field(description="Provider adapter name that serviced the request")
    usage: TokenUsage = Field(description="Normalized token and cost accounting data")
    finish_reason: str | None = Field(default="stop", description="Generation completion reason")
    latency_ms: float = Field(
        default=0.0, ge=0.0, description="Wall-clock invocation latency in milliseconds"
    )


class LLMStreamChunk(BaseModel):
    """Incremental delta chunk yielded during streamed token generation."""

    model_config = ConfigDict(frozen=True)

    delta: str = Field(description="Incremental token string slice")
    model: str = Field(description="Model identifier generating the chunk")
    finish_reason: str | None = Field(
        default=None, description="Completion reason if terminal chunk"
    )
    usage: TokenUsage | None = Field(
        default=None, description="Terminal token usage metrics if provided by vendor"
    )


class EmbeddingRequest(BaseModel):
    """Standardized request for generating dense vector embeddings from text batches."""

    model_config = ConfigDict(frozen=True)

    texts: list[str] = Field(description="Batch of non-empty text strings to embed")
    model: str | None = Field(
        default=None, description="Target embedding model (falls back to gateway default)"
    )
    dimensions: int | None = Field(
        default=None, description="Desired vector dimensionality if supported by model"
    )


class EmbeddingResponse(BaseModel):
    """Unified embedding result containing float vectors for each input text."""

    model_config = ConfigDict(frozen=True)

    embeddings: list[list[float]] = Field(description="Ordered list of embedding float vectors")
    model: str = Field(description="Model utilized for vector generation")
    provider: str = Field(description="Provider adapter servicing the embedding call")
    dimensions: int = Field(description="Dimensionality of each generated vector")
    usage: TokenUsage = Field(description="Token accounting for the embedded batch")
    latency_ms: float = Field(default=0.0, ge=0.0, description="Invocation latency in milliseconds")


class ProviderHealthStatus(BaseModel):
    """Operational health diagnostic status of an individual AI provider."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(description="Provider name")
    is_healthy: bool = Field(description="Liveness status of the provider integration")
    latency_ms: float = Field(description="Ping or readiness latency in milliseconds")
    message: str = Field(description="Descriptive operational status or error message")


class BaseAIProvider(ABC):
    """Abstract interface for vendor-specific AI adapter implementations."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Unique provider identifier (e.g. 'openai', 'anthropic', 'mock')."""
        ...

    @abstractmethod
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a non-streaming chat completion request against the provider."""
        ...

    @abstractmethod
    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Stream incremental token chunks from the provider."""
        ...

    @abstractmethod
    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate vector embeddings for input text strings."""
        ...

    @abstractmethod
    async def check_health(self) -> ProviderHealthStatus:
        """Verify provider reachability and credential validity."""
        ...
