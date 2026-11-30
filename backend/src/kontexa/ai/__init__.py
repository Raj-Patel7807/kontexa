"""AI gateway and provider abstraction module for Kontexa.

Isolates LLM and embedding vendor dependencies behind clean domain contracts,
providing model registry management, token usage normalization, prompt templates,
and offline mock test adapters.
"""

from kontexa.ai.exceptions import (
    AIAuthenticationError,
    AIInvalidRequestError,
    AIProviderError,
    AIProviderUnavailableError,
    AIRateLimitError,
    AITimeoutError,
    ModelNotFoundError,
    PromptTemplateError,
    map_provider_error,
)
from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import (
    BaseAIProvider,
    EmbeddingRequest,
    EmbeddingResponse,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    LLMStreamChunk,
    ProviderHealthStatus,
    Role,
    TokenUsage,
)
from kontexa.ai.models import (
    ModelCapability,
    ModelSpec,
    calculate_token_cost,
    get_model_spec,
    list_supported_models,
)
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.ai.providers.openai import OpenAIProvider
from kontexa.ai.templates import (
    PromptTemplate,
    PromptTemplateRegistry,
    default_registry,
)

__all__ = [
    "AIGateway",
    "AIAuthenticationError",
    "AIInvalidRequestError",
    "AIProviderError",
    "AIProviderUnavailableError",
    "AIRateLimitError",
    "AITimeoutError",
    "BaseAIProvider",
    "EmbeddingRequest",
    "EmbeddingResponse",
    "LLMMessage",
    "LLMRequest",
    "LLMResponse",
    "LLMStreamChunk",
    "MockAIProvider",
    "ModelCapability",
    "ModelNotFoundError",
    "ModelSpec",
    "OpenAIProvider",
    "PromptTemplate",
    "PromptTemplateError",
    "PromptTemplateRegistry",
    "ProviderHealthStatus",
    "Role",
    "TokenUsage",
    "calculate_token_cost",
    "default_registry",
    "get_model_spec",
    "list_supported_models",
    "map_provider_error",
]
