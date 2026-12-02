"""Google Gemini AI provider adapter implementation using asynchronous HTTPX client."""

import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from kontexa.ai.exceptions import AIAuthenticationError, AIProviderError, map_provider_error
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


class GeminiProvider(BaseAIProvider):
    """Production provider adapter communicating with Google Gemini REST endpoints."""

    def __init__(
        self,
        api_key: str | None,
        api_base: str = "https://generativelanguage.googleapis.com/v1beta",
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
        return "gemini"

    def _require_api_key(self) -> str:
        """Verify Gemini API key is configured before making outbound requests."""
        if not self._api_key:
            raise AIAuthenticationError(
                message="Gemini API key is missing or unconfigured.",
                provider=self.provider_name,
            )
        return self._api_key

    def _build_contents(
        self, request: LLMRequest
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """Convert normalized LLMMessages into Gemini systemInstruction and contents."""
        system_parts: list[dict[str, str]] = []
        contents: list[dict[str, Any]] = []
        for msg in request.messages:
            if msg.role == "system":
                system_parts.append({"text": msg.content})
            else:
                role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": msg.content}]})

        system_instruction = {"parts": system_parts} if system_parts else None
        return system_instruction, contents

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Execute a non-streaming Gemini generateContent completion."""
        api_key = self._require_api_key()
        model = request.model or "gemini-2.0-flash"
        system_instruction, contents = self._build_contents(request)

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": request.temperature,
                **({"maxOutputTokens": request.max_tokens} if request.max_tokens else {}),
            },
        }
        if system_instruction:
            payload["systemInstruction"] = system_instruction

        url = f"{self._api_base}/models/{model}:generateContent?key={api_key}"
        start_time = time.perf_counter()

        try:
            if self._custom_client is not None:
                resp = await self._custom_client.post(
                    url, json=payload, timeout=self._default_timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._default_timeout) as client:
                    resp = await client.post(url, json=payload)

            if resp.status_code != 200:
                raise AIProviderError(
                    message=resp.text[:300],
                    provider=self.provider_name,
                    status_code=resp.status_code,
                )

            data = resp.json()
        except httpx.HTTPError as exc:
            raise map_provider_error(exc, self.provider_name) from exc

        latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
        candidates = data.get("candidates", [])
        text = ""
        finish_reason = "stop"
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
            finish_reason = str(candidates[0].get("finishReason", "STOP")).lower()

        usage_meta = data.get("usageMetadata", {})
        prompt_tokens = int(usage_meta.get("promptTokenCount", 0))
        completion_tokens = int(usage_meta.get("candidatesTokenCount", 0))
        total_tokens = int(usage_meta.get("totalTokenCount", prompt_tokens + completion_tokens))
        cost_usd, _ = calculate_token_cost(model, prompt_tokens, completion_tokens)

        return LLMResponse(
            content=text,
            model=model,
            provider=self.provider_name,
            finish_reason=finish_reason,
            latency_ms=latency_ms,
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
            ),
        )

    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        """Stream incremental token chunks from Gemini streamGenerateContent SSE."""
        api_key = self._require_api_key()
        model = request.model or "gemini-2.0-flash"
        system_instruction, contents = self._build_contents(request)

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": request.temperature},
        }
        if system_instruction:
            payload["systemInstruction"] = system_instruction

        url = f"{self._api_base}/models/{model}:streamGenerateContent?alt=sse&key={api_key}"

        async def _stream() -> AsyncIterator[LLMStreamChunk]:
            client_cm = (
                None
                if self._custom_client is not None
                else httpx.AsyncClient(timeout=self._default_timeout)
            )
            client = self._custom_client if self._custom_client is not None else client_cm
            assert client is not None
            try:
                async with client.stream("POST", url, json=payload) as resp:
                    if resp.status_code != 200:
                        body = await resp.aread()
                        raise AIProviderError(
                            message=body.decode("utf-8", "ignore")[:300],
                            provider=self.provider_name,
                            status_code=resp.status_code,
                        )
                    async for line in resp.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        raw_json = line[6:].strip()
                        if not raw_json:
                            continue
                        chunk_data = json.loads(raw_json)
                        candidates = chunk_data.get("candidates", [])
                        if not candidates:
                            continue
                        parts = candidates[0].get("content", {}).get("parts", [])
                        delta = "".join(p.get("text", "") for p in parts)
                        if delta:
                            yield LLMStreamChunk(delta=delta, model=model)
            finally:
                if client_cm is not None:
                    await client_cm.aclose()

        async for chunk in _stream():
            yield chunk

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        """Generate dense vector embeddings using Gemini batchEmbedContents."""
        api_key = self._require_api_key()
        model = request.model or "text-embedding-004"
        url = f"{self._api_base}/models/{model}:batchEmbedContents?key={api_key}"
        payload = {
            "requests": [
                {"model": f"models/{model}", "content": {"parts": [{"text": text}]}}
                for text in request.texts
            ]
        }

        try:
            if self._custom_client is not None:
                resp = await self._custom_client.post(
                    url, json=payload, timeout=self._default_timeout
                )
            else:
                async with httpx.AsyncClient(timeout=self._default_timeout) as client:
                    resp = await client.post(url, json=payload)

            if resp.status_code != 200:
                raise AIProviderError(
                    message=resp.text[:300],
                    provider=self.provider_name,
                    status_code=resp.status_code,
                )
            data = resp.json()
        except httpx.HTTPError as exc:
            raise map_provider_error(exc, self.provider_name) from exc

        embeddings = [item["values"] for item in data.get("embeddings", [])]
        dims = len(embeddings[0]) if embeddings else 768
        return EmbeddingResponse(
            embeddings=embeddings,
            model=model,
            provider=self.provider_name,
            dimensions=dims,
            usage=TokenUsage(prompt_tokens=0, completion_tokens=0, total_tokens=0, cost_usd=0.0),
        )

    async def check_health(self) -> ProviderHealthStatus:
        """Verify Gemini API reachability and API key validity."""
        if not self._api_key:
            return ProviderHealthStatus(
                provider=self.provider_name,
                is_healthy=False,
                latency_ms=0.0,
                error_message="GEMINI_API_KEY is not configured.",
            )
        url = f"{self._api_base}/models?key={self._api_key}"
        start_time = time.perf_counter()
        try:
            if self._custom_client is not None:
                resp = await self._custom_client.get(url, timeout=5.0)
            else:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.get(url)
            latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            return ProviderHealthStatus(
                provider=self.provider_name,
                is_healthy=resp.status_code == 200,
                latency_ms=latency_ms,
                error_message=None if resp.status_code == 200 else f"HTTP {resp.status_code}",
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)
            return ProviderHealthStatus(
                provider=self.provider_name,
                is_healthy=False,
                latency_ms=latency_ms,
                error_message=str(exc),
            )
