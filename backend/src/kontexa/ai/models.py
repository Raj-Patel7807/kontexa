"""Model registry, capability tracking, and pricing calculations.

Maintains normalized metadata, context limits, and per-token pricing metrics
for supported foundational LLMs and embedding models.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from kontexa.ai.exceptions import ModelNotFoundError


class ModelCapability(StrEnum):
    """Supported computational capabilities for AI models."""

    CHAT = "chat"
    EMBEDDING = "embedding"


class ModelSpec(BaseModel):
    """Operational specification and cost structure for a foundational model."""

    model_config = ConfigDict(frozen=True)

    model_name: str = Field(description="Unique model identifier (e.g. 'gpt-4o-mini')")
    provider: str = Field(description="Provider adapter handling this model ('openai', 'mock')")
    capability: ModelCapability = Field(description="Functional model classification")
    context_window: int = Field(gt=0, description="Maximum total token context capacity")
    max_output_tokens: int = Field(gt=0, description="Maximum generation token ceiling")
    input_cost_per_million: float = Field(
        ge=0.0, description="Cost in USD per 1,000,000 prompt tokens"
    )
    output_cost_per_million: float = Field(
        ge=0.0, description="Cost in USD per 1,000,000 generated completion tokens"
    )
    embedding_dimensions: int | None = Field(
        default=None, description="Output vector dimensionality if embedding model"
    )
    description: str = Field(description="Brief architectural description of the model")


# Static registry of supported production and development models
MODEL_REGISTRY: dict[str, ModelSpec] = {
    # OpenAI Flagship & Cost-Optimized Chat Models
    "gpt-4o": ModelSpec(
        model_name="gpt-4o",
        provider="openai",
        capability=ModelCapability.CHAT,
        context_window=128000,
        max_output_tokens=4096,
        input_cost_per_million=2.50,
        output_cost_per_million=10.00,
        description="High-intelligence flagship multi-modal reasoning model.",
    ),
    "gpt-4o-mini": ModelSpec(
        model_name="gpt-4o-mini",
        provider="openai",
        capability=ModelCapability.CHAT,
        context_window=128000,
        max_output_tokens=16384,
        input_cost_per_million=0.15,
        output_cost_per_million=0.60,
        description="Fast, low-latency, cost-efficient model for code workflows.",
    ),
    # OpenAI Dense Vector Embedding Models
    "text-embedding-3-small": ModelSpec(
        model_name="text-embedding-3-small",
        provider="openai",
        capability=ModelCapability.EMBEDDING,
        context_window=8191,
        max_output_tokens=1,
        input_cost_per_million=0.02,
        output_cost_per_million=0.0,
        embedding_dimensions=1536,
        description="Industry standard 1536-dimensional semantic dense embedding model.",
    ),
    "text-embedding-3-large": ModelSpec(
        model_name="text-embedding-3-large",
        provider="openai",
        capability=ModelCapability.EMBEDDING,
        context_window=8191,
        max_output_tokens=1,
        input_cost_per_million=0.13,
        output_cost_per_million=0.0,
        embedding_dimensions=3072,
        description="High-precision 3072-dimensional semantic dense embedding model.",
    ),
    # Google Gemini Chat & Embedding Models
    "gemini-2.0-flash": ModelSpec(
        model_name="gemini-2.0-flash",
        provider="gemini",
        capability=ModelCapability.CHAT,
        context_window=1048576,
        max_output_tokens=8192,
        input_cost_per_million=0.10,
        output_cost_per_million=0.40,
        description="Fast, high-throughput Google Gemini 2.0 Flash model.",
    ),
    "gemini-1.5-pro": ModelSpec(
        model_name="gemini-1.5-pro",
        provider="gemini",
        capability=ModelCapability.CHAT,
        context_window=2097152,
        max_output_tokens=8192,
        input_cost_per_million=1.25,
        output_cost_per_million=5.00,
        description="High-reasoning Google Gemini 1.5 Pro model with 2M context.",
    ),
    "text-embedding-004": ModelSpec(
        model_name="text-embedding-004",
        provider="gemini",
        capability=ModelCapability.EMBEDDING,
        context_window=2048,
        max_output_tokens=1,
        input_cost_per_million=0.0,
        output_cost_per_million=0.0,
        embedding_dimensions=768,
        description="Google Gemini 768-dimensional semantic embedding model.",
    ),
    # Deterministic Mock Models for Offline CI and Development
    "mock-chat": ModelSpec(
        model_name="mock-chat",
        provider="mock",
        capability=ModelCapability.CHAT,
        context_window=32768,
        max_output_tokens=4096,
        input_cost_per_million=0.0,
        output_cost_per_million=0.0,
        description="Deterministic in-memory mock completion model for tests.",
    ),
    "mock-embedding": ModelSpec(
        model_name="mock-embedding",
        provider="mock",
        capability=ModelCapability.EMBEDDING,
        context_window=8191,
        max_output_tokens=1,
        input_cost_per_million=0.0,
        output_cost_per_million=0.0,
        embedding_dimensions=1536,
        description="Deterministic 1536-dimensional mock embedding model for tests.",
    ),
}


def get_model_spec(model_name: str) -> ModelSpec:
    """Retrieve operational specs for a model, raising ModelNotFoundError if unregistered."""
    spec = MODEL_REGISTRY.get(model_name)
    if not spec:
        raise ModelNotFoundError(model_name)
    return spec


def calculate_token_cost(
    model_name: str, prompt_tokens: int, completion_tokens: int
) -> tuple[float, int]:
    """Calculate normalized token financial cost.

    Returns:
        tuple[float, int]: (cost_usd, cost_cents) where cost_usd is precise to 6 decimals,
        and cost_cents is rounded to the nearest integer cent for billing records.
    """
    try:
        spec = get_model_spec(model_name)
    except ModelNotFoundError:
        # Fallback to zero cost if custom or untracked model
        return 0.0, 0

    prompt_cost = (prompt_tokens / 1_000_000.0) * spec.input_cost_per_million
    completion_cost = (completion_tokens / 1_000_000.0) * spec.output_cost_per_million
    total_cost_usd = round(prompt_cost + completion_cost, 6)
    cost_cents = max(0, round(total_cost_usd * 100))

    return total_cost_usd, cost_cents


def list_supported_models(capability: ModelCapability | None = None) -> list[ModelSpec]:
    """List all registered models, optionally filtered by capability."""
    if capability is None:
        return list(MODEL_REGISTRY.values())
    return [spec for spec in MODEL_REGISTRY.values() if spec.capability == capability]
