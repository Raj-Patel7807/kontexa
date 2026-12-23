"""AI domain exception hierarchy and safe external error normalization.

Guarantees that third-party vendor errors, stack traces, private API endpoints,
and authentication secrets are never leaked to end users or API clients.
"""

import logging
import re
from collections.abc import Mapping

from fastapi import status

from kontexa.core.exceptions import KontexaError

logger = logging.getLogger(__name__)


class AIProviderError(KontexaError):
    """Base domain exception for failures originating in AI provider gateways."""

    def __init__(
        self,
        message: str,
        provider: str = "unknown",
        code: str = "AI_PROVIDER_ERROR",
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        retryable: bool = False,
        safe_message: str | None = None,
    ) -> None:
        self.provider = provider
        self.retryable = retryable
        self.safe_message = (
            safe_message or "An error occurred while communicating with the AI service."
        )
        # Call super with sanitized message to avoid leaking raw traces
        super().__init__(self.safe_message, code=code, status_code=status_code)
        self.internal_message = message


class AIAuthenticationError(AIProviderError):
    """Raised when vendor credentials or API keys are rejected or missing."""

    def __init__(
        self,
        message: str = "Provider authentication failed",
        provider: str = "unknown",
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            code="AI_AUTHENTICATION_ERROR",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            retryable=False,
            safe_message=(
                "AI provider authentication failed. Please verify server-side configuration."
            ),
        )


class AIRateLimitError(AIProviderError):
    """Raised when the provider's token quota or request rate limit is exceeded."""

    def __init__(
        self,
        message: str = "Provider rate limit reached",
        provider: str = "unknown",
        retry_after_seconds: float | None = None,
    ) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(
            message=message,
            provider=provider,
            code="AI_RATE_LIMIT_EXCEEDED",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            retryable=True,
            safe_message="AI provider request limit reached. Please wait a moment and try again.",
        )


class AITimeoutError(AIProviderError):
    """Raised when an outbound AI provider request exceeds configured timeout limits."""

    def __init__(
        self,
        message: str = "Provider request timed out",
        provider: str = "unknown",
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            code="AI_REQUEST_TIMEOUT",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            retryable=True,
            safe_message=(
                "The AI provider did not respond within the allocated timeframe. Please retry."
            ),
        )


class AIInvalidRequestError(AIProviderError):
    """Raised when model inputs (e.g. context length, schema, parameters) are malformed."""

    def __init__(
        self,
        message: str = "Invalid AI request parameters",
        provider: str = "unknown",
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            code="AI_INVALID_REQUEST",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            retryable=False,
            safe_message=message,
        )


class AIProviderUnavailableError(AIProviderError):
    """Raised when the upstream provider experiences transient outages or server errors."""

    def __init__(
        self,
        message: str = "Provider service unavailable",
        provider: str = "unknown",
    ) -> None:
        super().__init__(
            message=message,
            provider=provider,
            code="AI_SERVICE_UNAVAILABLE",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            retryable=True,
            safe_message=(
                "The AI provider is experiencing temporary downtime. Please retry shortly."
            ),
        )


class ModelNotFoundError(KontexaError):
    """Raised when a requested model is not configured or recognized by the gateway."""

    def __init__(self, model_name: str) -> None:
        super().__init__(
            message=f"Model '{model_name}' is not registered or supported by the AI gateway.",
            code="MODEL_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )


def map_provider_error(exc: Exception, provider: str) -> AIProviderError:
    """Normalize vendor, HTTP, and socket exceptions into sanitized domain AIProviderError.

    Strips authorization headers, internal URLs, and connection traces from the user-facing message.
    """
    if isinstance(exc, AIProviderError):
        return exc

    exc_str = str(exc)
    exc_type = type(exc).__name__

    # Log full diagnostic details strictly on the server
    logger.warning("AI provider error caught [%s/%s]: %s", provider, exc_type, exc_str)

    # Inspect HTTP status if available (e.g. httpx.HTTPStatusError)
    status_code: int | None = getattr(getattr(exc, "response", None), "status_code", None)

    if status_code == 401 or status_code == 403:
        return AIAuthenticationError(message=f"Provider auth error: {exc_str}", provider=provider)
    elif status_code == 429:
        response = getattr(exc, "response", None)
        return AIRateLimitError(
            message=f"Provider rate limit: {exc_str}",
            provider=provider,
            retry_after_seconds=retry_after(
                getattr(response, "text", ""), getattr(response, "headers", None)
            ),
        )
    elif status_code in (400, 422):
        return AIInvalidRequestError(
            message="The AI provider rejected the request format or context window limit.",
            provider=provider,
        )
    elif status_code in (500, 502, 503):
        return AIProviderUnavailableError(
            message=f"Provider upstream failure (HTTP {status_code})", provider=provider
        )

    # Inspect timeouts
    if "timeout" in exc_type.lower() or "timeout" in exc_str.lower():
        return AITimeoutError(
            message=f"Outbound AI request timed out: {exc_str}", provider=provider
        )

    # General network or connection failure
    if "connect" in exc_type.lower() or "connection" in exc_str.lower():
        return AIProviderUnavailableError(
            message=f"Network connection failed to provider: {exc_str}", provider=provider
        )

    # Catch-all fallback
    return AIProviderError(
        message=f"Unhandled provider error: {exc_str}",
        provider=provider,
        code="AI_PROVIDER_ERROR",
        status_code=status.HTTP_502_BAD_GATEWAY,
        retryable=False,
    )


_RETRY_DELAY = re.compile(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"')


def retry_after(body: str, headers: Mapping[str, str] | None = None) -> float | None:
    """Seconds a provider asked to wait: the Retry-After header or Gemini's retryDelay."""
    header = (headers or {}).get("retry-after")
    if header:
        try:
            return max(0.0, float(header))
        except ValueError:
            pass  # an HTTP date; the caller's backoff applies
    match = _RETRY_DELAY.search(body or "")
    return float(match.group(1)) if match else None


def provider_error_from_status(
    status_code: int, body: str, provider: str, headers: Mapping[str, str] | None = None
) -> AIProviderError:
    """Map a provider's HTTP error so that rate limits and outages are retried."""
    detail = f"HTTP {status_code}: {body[:300]}"
    if status_code in (401, 403):
        return AIAuthenticationError(message=detail, provider=provider)
    if status_code == 429:
        return AIRateLimitError(
            message=detail, provider=provider, retry_after_seconds=retry_after(body, headers)
        )
    if status_code >= 500:
        return AIProviderUnavailableError(message=detail, provider=provider)
    error = AIInvalidRequestError(message=detail, provider=provider)
    error.safe_message = error.message = "The AI provider rejected the request."
    return error
