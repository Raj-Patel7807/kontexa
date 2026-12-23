"""OpenAI AI provider adapter implementation using asynchronous HTTPX client."""

import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from kontexa.ai.exceptions import (
    AIAuthenticationError,
    AIProviderError,
    map_provider_error,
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
from kontexa.ai.models import calculate_token_cost

logger = logging.getLogger(__name__)


def _usage(model: str, raw: dict[str, Any]) -> TokenUsage:
    prompt = int(raw.get("prompt_tokens", 0))
    completion = int(raw.get("completion_tokens", 0))
    cost_usd, cost_cents = calculate_token_cost(model, prompt, completion)
    return TokenUsage(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
        cost_usd=cost_usd,
        cost_cents=cost_cents,
    )


class OpenAIProvider(BaseAIProvider):
    """Production provider adapter communicating with OpenAI or OpenAI-compatible REST endpoints.

    Vendor SDKs are strictly avoided in favor of direct HTTP/TLS communication via httpx.
    Authentication secrets remain exclusively on the server and are never serialized or logged.
    """

    max_embedding_batch = 256

    def __init__(
        self,
        api_key: str | None,
        api_base: str = "https://api.openai.com/v1",
        default_timeout: float = 30.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._api_base = api_base.rstrip("/")
        self._default_timeout = default_timeout
        self._custom_client = http_client

    @property
    def provider_name(self) -> str:
        """Provider adapter identifier."""
        return "openai"

    def _get_headers(self) -> dict[str, str]:
        """Construct authorization headers, verifying presence of API key."""
        if not self._api_key:
            raise AIAuthenticationError(
                message="OpenAI API key is missing or unconfigured.",
                provider=self.provider_name,
            )
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Kontexa-AIGateway/1.0",
        }

    def _build_messages_payload(self, request: LLMRequest) -> list[dict[str, str]]:
        """Format request messages into the OpenAI Chat Completion wire schema."""
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})

        for msg in request.messages:
            payload: dict[str, str] = {"role": msg.role, "content": msg.content}
            if msg.name:
                payload["name"] = msg.name
            messages.append(payload)

        return messages

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Dispatch chat completion to OpenAI /v1/chat/completions."""
        model_name = request.model or "gpt-4o-mini"
        endpoint = f"{self._api_base}/chat/completions"
        headers = self._get_headers()
        timeout = request.timeout_seconds or self._default_timeout

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": self._build_messages_payload(request),
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": False,
        }
        if request.json_output:
            payload["response_format"] = {"type": "json_object"}

        start_time = time.perf_counter()
        try:
            if self._custom_client:
                response = await self._custom_client.post(
                    endpoint, json=payload, headers=headers, timeout=timeout
                )
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(endpoint, json=payload, headers=headers)

            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            raise map_provider_error(exc, provider=self.provider_name) from None

        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # Parse completion choice
        choices = data.get("choices", [])
        if not choices:
            raise AIProviderError(
                message="OpenAI API returned an empty choices list.",
                provider=self.provider_name,
            )

        content = choices[0].get("message", {}).get("content") or ""
        finish_reason = choices[0].get("finish_reason", "stop")

        return LLMResponse(
            content=content,
            model=model_name,
            provider=self.provider_name,
            usage=_usage(model_name, data.get("usage", {})),
            finish_reason=finish_reason,
            latency_ms=latency_ms,
        )

    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Stream token deltas using Server-Sent Events from OpenAI /v1/chat/completions."""
        model_name = request.model or "gpt-4o-mini"
        endpoint = f"{self._api_base}/chat/completions"
        headers = self._get_headers()
        timeout = request.timeout_seconds or self._default_timeout

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": self._build_messages_payload(request),
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }

        try:
            client = self._custom_client or httpx.AsyncClient(timeout=timeout)
            try:
                async with client.stream(
                    "POST", endpoint, json=payload, headers=headers
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        line = line.strip()
                        if not line or not line.startswith("data: "):
                            continue

                        data_str = line[6:].strip()
                        if data_str == "[DONE]":
                            break

                        try:
                            chunk_data = json.loads(data_str)
                            if raw_usage := chunk_data.get("usage"):
                                yield LLMStreamChunk(
                                    delta="", model=model_name, usage=_usage(model_name, raw_usage)
                                )
                            choices = chunk_data.get("choices", [])
                            if not choices:
                                continue

                            delta = choices[0].get("delta", {}).get("content") or ""
                            finish_reason = choices[0].get("finish_reason")
                            if delta or finish_reason:
                                yield LLMStreamChunk(
                                    delta=delta,
                                    model=model_name,
                                    finish_reason=finish_reason,
                                )
                        except json.JSONDecodeError:
                            continue
            finally:
                if self._custom_client is None:
                    await client.aclose()
        except Exception as exc:
            raise map_provider_error(exc, provider=self.provider_name) from None

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate dense vector embeddings via OpenAI /v1/embeddings."""
        model_name = request.model or "text-embedding-3-small"
        endpoint = f"{self._api_base}/embeddings"
        headers = self._get_headers()
        timeout = self._default_timeout

        payload: dict[str, Any] = {
            "model": model_name,
            "input": request.texts,
        }
        if request.dimensions:
            payload["dimensions"] = request.dimensions

        start_time = time.perf_counter()
        try:
            if self._custom_client:
                response = await self._custom_client.post(
                    endpoint, json=payload, headers=headers, timeout=timeout
                )
            else:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.post(endpoint, json=payload, headers=headers)

            response.raise_for_status()
            data = response.json()
        except Exception as exc:
            raise map_provider_error(exc, provider=self.provider_name) from None

        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

        data_items = data.get("data", [])
        # Ensure ordered by index
        sorted_items = sorted(data_items, key=lambda item: item.get("index", 0))
        embeddings = [item["embedding"] for item in sorted_items]

        dimensions = len(embeddings[0]) if embeddings else (request.dimensions or 1536)

        raw_usage = data.get("usage", {})
        prompt_tokens = int(raw_usage.get("prompt_tokens", 0))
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
            latency_ms=latency_ms,
        )

    async def check_health(self) -> ProviderHealthStatus:
        """Perform a low-overhead liveness and authentication probe against /v1/models."""
        endpoint = f"{self._api_base}/models"
        start_time = time.perf_counter()

        if not self._api_key:
            return ProviderHealthStatus(
                provider=self.provider_name,
                is_healthy=False,
                latency_ms=0.0,
                message="OpenAI API key is unconfigured on the server.",
            )

        try:
            headers = self._get_headers()
            if self._custom_client:
                response = await self._custom_client.get(endpoint, headers=headers, timeout=5.0)
            else:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    response = await client.get(endpoint, headers=headers)

            response.raise_for_status()
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return ProviderHealthStatus(
                provider=self.provider_name,
                is_healthy=True,
                latency_ms=latency_ms,
                message="OpenAI provider is operational and credentials verified.",
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
            mapped_err = map_provider_error(exc, provider=self.provider_name)
            return ProviderHealthStatus(
                provider=self.provider_name,
                is_healthy=False,
                latency_ms=latency_ms,
                message=mapped_err.safe_message,
            )
