"""API route handlers for AI Gateway models, health checks, completions, and prompt templates."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import EmbeddingRequest, LLMMessage, LLMRequest
from kontexa.ai.models import ModelCapability
from kontexa.api.deps import get_ai_gateway, get_current_user, require_csrf
from kontexa.database.models.users import User
from kontexa.schemas.ai import (
    AIHealthResponse,
    ChatCompletionRequest,
    ChatCompletionResponse,
    EmbeddingGenerationRequest,
    EmbeddingGenerationResponse,
    ModelInfoResponse,
    PromptRenderRequest,
    PromptRenderResponse,
    PromptTemplateResponse,
    TokenUsageResponse,
)

router = APIRouter(prefix="/ai", tags=["AI Gateway"])


@router.get(
    "/models",
    response_model=list[ModelInfoResponse],
    status_code=status.HTTP_200_OK,
    summary="List supported foundational models",
    description="Inspect registered models, context ceilings, capabilities, and per-token pricing.",
)
async def list_models(
    capability: str | None = Query(
        default=None, description="Filter models by capability ('chat' or 'embedding')"
    ),
    gateway: Annotated[AIGateway, Depends(get_ai_gateway)] = None,  # type: ignore[assignment]
) -> list[ModelInfoResponse]:
    """Retrieve specifications for all configured foundational AI models."""
    cap_enum = ModelCapability(capability) if capability else None
    specs = gateway.list_models()
    if cap_enum:
        specs = [s for s in specs if s.capability == cap_enum]

    return [
        ModelInfoResponse(
            model_name=s.model_name,
            provider=s.provider,
            capability=s.capability.value,
            context_window=s.context_window,
            max_output_tokens=s.max_output_tokens,
            input_cost_per_million=s.input_cost_per_million,
            output_cost_per_million=s.output_cost_per_million,
            embedding_dimensions=s.embedding_dimensions,
            description=s.description,
        )
        for s in specs
    ]


@router.get(
    "/health",
    response_model=AIHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Probe AI provider health and liveness",
    description="Verify active connectivity and latency of target AI provider.",
)
async def check_provider_health(
    current_user: Annotated[User, Depends(get_current_user)],
    provider: str | None = Query(
        default=None,
        description="Target provider adapter ('mock', 'openai'). Defaults to application default.",
    ),
    gateway: Annotated[AIGateway, Depends(get_ai_gateway)] = None,  # type: ignore[assignment]
) -> AIHealthResponse:
    """Execute operational health verification against an AI provider."""
    health_status = await gateway.check_health(provider)
    return AIHealthResponse(
        provider=health_status.provider,
        is_healthy=health_status.is_healthy,
        latency_ms=health_status.latency_ms,
        message=health_status.message,
    )


@router.post(
    "/completions",
    dependencies=[Depends(require_csrf)],
    response_model=ChatCompletionResponse,
    status_code=status.HTTP_200_OK,
    summary="Direct chat completion via gateway",
    description="Execute a chat completion with automatic retries and token accounting.",
)
async def generate_completion(
    payload: ChatCompletionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> ChatCompletionResponse:
    """Dispatch non-streaming completion request through the AI gateway."""
    llm_messages = [
        LLMMessage(role=m.role, content=m.content, name=m.name) for m in payload.messages
    ]

    llm_request = LLMRequest(
        messages=llm_messages,
        system_prompt=payload.system_prompt,
        model=payload.model,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
    )

    response = await gateway.generate_chat(request=llm_request, user_id=current_user.id)

    return ChatCompletionResponse(
        content=response.content,
        model=response.model,
        provider=response.provider,
        usage=TokenUsageResponse(
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            total_tokens=response.usage.total_tokens,
            cost_usd=response.usage.cost_usd,
            cost_cents=response.usage.cost_cents,
        ),
        finish_reason=response.finish_reason,
        latency_ms=response.latency_ms,
    )


@router.post(
    "/embeddings",
    dependencies=[Depends(require_csrf)],
    response_model=EmbeddingGenerationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate dense vector embeddings",
    description="Convert batch of text into normalized vector embeddings via the gateway.",
)
async def generate_embeddings(
    payload: EmbeddingGenerationRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> EmbeddingGenerationResponse:
    """Generate dense vector embeddings via AI gateway."""
    emb_request = EmbeddingRequest(
        texts=payload.texts,
        model=payload.model,
        dimensions=payload.dimensions,
    )

    response = await gateway.generate_embeddings(request=emb_request, user_id=current_user.id)

    return EmbeddingGenerationResponse(
        embeddings=response.embeddings,
        model=response.model,
        provider=response.provider,
        dimensions=response.dimensions,
        usage=TokenUsageResponse(
            prompt_tokens=response.usage.prompt_tokens,
            completion_tokens=response.usage.completion_tokens,
            total_tokens=response.usage.total_tokens,
            cost_usd=response.usage.cost_usd,
            cost_cents=response.usage.cost_cents,
        ),
        latency_ms=response.latency_ms,
    )


@router.get(
    "/templates",
    response_model=list[PromptTemplateResponse],
    status_code=status.HTTP_200_OK,
    summary="List registered prompt templates",
    description="Inspect available versioned prompt templates and required variable schemas.",
)
async def list_templates(
    gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> list[PromptTemplateResponse]:
    """List all registered versioned prompt templates."""
    from kontexa.ai.templates import default_registry

    templates = default_registry.list_templates()
    return [
        PromptTemplateResponse(
            name=t.name,
            version=t.version,
            description=t.description,
            required_variables=sorted(t.required_variables),
            optional_variables=sorted(t.optional_variables),
        )
        for t in templates
    ]


@router.post(
    "/templates/{name}/render",
    response_model=PromptRenderResponse,
    status_code=status.HTTP_200_OK,
    summary="Render and validate a prompt template",
    description="Test variable interpolation and validation on a versioned prompt template.",
)
async def render_template(
    name: str,
    payload: PromptRenderRequest,
    gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> PromptRenderResponse:
    """Interpolate and render a versioned prompt template."""
    template = gateway.get_prompt_template(name=name, version=payload.version)
    rendered = template.render(**payload.variables)
    return PromptRenderResponse(
        name=template.name,
        version=template.version,
        rendered_prompt=rendered,
    )
