"""Structured logging configuration and Request ID context tracking for Kontexa."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from contextvars import ContextVar

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Context variable holding the active request correlation ID across async tasks
request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")

# Compiled patterns for redacting secrets and sensitive tokens from log output
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9_]{10,}\b"), r"\1_[REDACTED]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{10,}\b"), "github_pat_[REDACTED]"),
    (re.compile(r"\blin_(?:api|oauth)_[A-Za-z0-9_\-]{6,}\b"), "lin_[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"), "sk-[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AKIA[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}"), "AIza[REDACTED]"),
    (re.compile(r"([?&](?:key|api_key|access_token)=)[^&\s\"']+", re.IGNORECASE), r"\1[REDACTED]"),
    (
        re.compile(
            r'(["\']?(?:password|secret|token|api_key|access_token|refresh_token)["\']?\s*[:=]\s*["\']?)[^"\'\s,}]+',
            re.IGNORECASE,
        ),
        r"\1[REDACTED]",
    ),
]


def redact_secrets(text: str) -> str:
    """Scrub known credential, token, and secret patterns from a string."""
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _redact_arg(value: object) -> object:
    """Redact strings and objects such as httpx.URL whose text may carry a credential."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    text = str(value)
    redacted = redact_secrets(text)
    return redacted if redacted != text else value


class SecretRedactionFilter(logging.Filter):
    """Logging filter that redacts secrets and tokens from log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(_redact_arg(a) for a in record.args)
        return True


class RequestIdFilter(logging.Filter):
    """Logging filter that injects the current request correlation ID into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


def configure_logging(log_level: str = "INFO") -> None:
    """Configure application-wide logging with request ID injection and secret redaction."""
    handler = logging.StreamHandler()
    handler.addFilter(RequestIdFilter())
    handler.addFilter(SecretRedactionFilter())
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(request_id)s] %(name)s: %(message)s"
    )
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    # Replace existing handlers with our configured handler
    root_logger.handlers = [handler]
    # HTTP client libraries log every request URL at INFO; keep them to warnings.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Middleware that assigns or propagates request correlation IDs and logs HTTP transactions."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Extract existing X-Request-ID or generate a new UUID4 identifier
        header_request_id = request.headers.get("x-request-id")
        request_id = header_request_id.strip() if header_request_id else str(uuid.uuid4())

        # Store in context variable for logging filter
        token = request_id_ctx.set(request_id)
        # Also store on request state so outer exception handlers can access it
        request.state.request_id = request_id
        start_time = time.perf_counter()

        logger = logging.getLogger("kontexa.api.access")
        logger.info("--> %s %s", request.method, request.url.path)

        try:
            response = await call_next(request)
            duration_ms = (time.perf_counter() - start_time) * 1000.0

            # Attach correlation ID to outbound response headers
            response.headers["x-request-id"] = request_id
            logger.info(
                "<-- %s %s status=%d duration=%.2fms",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
            return response

        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            logger.error(
                "<-- %s %s EXCEPTION=%s duration=%.2fms",
                request.method,
                request.url.path,
                type(exc).__name__,
                duration_ms,
            )
            raise

        finally:
            request_id_ctx.reset(token)
