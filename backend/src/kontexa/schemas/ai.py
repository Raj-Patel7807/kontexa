"""Pydantic request and response schemas for AI gateway API endpoints."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TokenUsageResponse(BaseModel):
    """Token consumption and financial cost metrics."""

    model_config = ConfigDict(from_attributes=True)

    prompt_tokens: int = Field(description="Tokens in input prompt")
    completion_tokens: int = Field(description="Tokens in generated completion")
    total_tokens: int = Field(description="Sum of prompt and completion tokens")
    cost_usd: float = Field(description="Cost in USD")
    cost_cents: int = Field(description="Cost in integer cents")


class ModelInfoResponse(BaseModel):
    """Specification details for a registered model."""

    model_config = ConfigDict(from_attributes=True)

    model_name: str = Field(description="Unique model name")
    provider: str = Field(description="Provider adapter name")
    capability: str = Field(description="Capability classification ('chat' or 'embedding')")
    context_window: int = Field(description="Maximum token context capacity")
    max_output_tokens: int = Field(description="Maximum generation token limit")
    input_cost_per_million: float = Field(description="USD cost per 1M prompt tokens")
    output_cost_per_million: float = Field(description="USD cost per 1M completion tokens")
    embedding_dimensions: int | None = Field(
        default=None, description="Vector dimension size if embedding model"
    )
    description: str = Field(description="Architectural description")


class AIHealthResponse(BaseModel):
    """Health diagnostic status response for an AI provider."""

    model_config = ConfigDict(from_attributes=True)

    provider: str = Field(description="Provider identifier")
    is_healthy: bool = Field(description="Liveness status of the provider integration")
    latency_ms: float = Field(description="Latency in milliseconds")
    message: str = Field(description="Operational diagnostic message")


class ChatCompletionMessage(BaseModel):
    """Single conversational turn message."""

    role: str = Field(description="Role identifier (system, user, assistant)")
    content: str = Field(description="Message text content")
    name: str | None = Field(default=None, description="Optional entity name")


class ChatCompletionRequest(BaseModel):
    """Request payload for direct non-streaming AI completions."""

    messages: list[ChatCompletionMessage] = Field(
        description="Chronological message sequence", min_length=1
    )
    system_prompt: str | None = Field(
        default=None, description="Optional system instruction override"
    )
    model: str | None = Field(default=None, description="Target model name")
    temperature: float = Field(default=0.2, ge=0.0, le=2.0, description="Sampling temperature")
    max_tokens: int = Field(default=4096, gt=0, description="Maximum tokens to generate")


class ChatCompletionResponse(BaseModel):
    """Response payload for chat completions."""

    content: str = Field(description="Generated response content")
    model: str = Field(description="Model used for generation")
    provider: str = Field(description="Provider adapter name")
    usage: TokenUsageResponse = Field(description="Normalized token usage metrics")
    finish_reason: str | None = Field(default="stop", description="Completion finish reason")
    latency_ms: float = Field(description="Request execution latency in milliseconds")


class EmbeddingGenerationRequest(BaseModel):
    """Request payload for batch vector embeddings generation."""

    texts: list[str] = Field(description="List of text strings to embed", min_length=1)
    model: str | None = Field(default=None, description="Target embedding model")
    dimensions: int | None = Field(default=None, description="Desired vector dimensions")


class EmbeddingGenerationResponse(BaseModel):
    """Response payload containing generated dense vector embeddings."""

    embeddings: list[list[float]] = Field(description="List of float embedding vectors")
    model: str = Field(description="Model utilized for vector generation")
    provider: str = Field(description="Provider adapter servicing the embedding call")
    dimensions: int = Field(description="Vector dimensions")
    usage: TokenUsageResponse = Field(description="Token accounting metrics")
    latency_ms: float = Field(description="Execution latency in milliseconds")


class PromptTemplateResponse(BaseModel):
    """Registered prompt template metadata."""

    name: str = Field(description="Template name")
    version: str = Field(description="Template version tag")
    description: str = Field(description="Template description")
    required_variables: list[str] = Field(description="Required variable placeholder names")
    optional_variables: list[str] = Field(description="Optional variable placeholder names")


class PromptRenderRequest(BaseModel):
    """Request payload for testing template interpolation."""

    variables: dict[str, Any] = Field(
        default_factory=dict, description="Key-value variable mapping to substitute"
    )
    version: str | None = Field(
        default=None, description="Specific template version (default: latest)"
    )


class PromptRenderResponse(BaseModel):
    """Response payload with rendered prompt text."""

    name: str = Field(description="Template name")
    version: str = Field(description="Rendered template version")
    rendered_prompt: str = Field(description="Fully interpolated prompt string")
