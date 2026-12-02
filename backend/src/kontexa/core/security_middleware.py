"""Security headers and sliding-window rate limiting middleware for Kontexa API."""

import time
from collections import defaultdict
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach standard HTTP security headers to every outbound API response."""

    def __init__(self, app: ASGIApp, app_env: str = "development") -> None:
        super().__init__(app)
        self.app_env = app_env

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("X-XSS-Protection", "1; mode=block")
        if self.app_env == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """In-memory sliding-window rate limiter keyed by client IP and route bucket."""

    def __init__(
        self,
        app: ASGIApp,
        default_limit: int = 120,
        auth_limit: int = 20,
        window_seconds: int = 60,
        enabled: bool = True,
    ) -> None:
        super().__init__(app)
        self.default_limit = default_limit
        self.auth_limit = auth_limit
        self.window_seconds = window_seconds
        self.enabled = enabled
        self._hits: dict[str, list[float]] = defaultdict(list)

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not self.enabled or request.url.path in {"/health", "/live", "/ready"}:
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        is_auth_route = "/auth/" in request.url.path or request.url.path.startswith("/auth")
        bucket = "auth" if is_auth_route else "api"
        limit = self.auth_limit if is_auth_route else self.default_limit

        key = f"rl:{client_ip}:{bucket}"
        try:
            from kontexa.database.redis import redis_client

            count = await redis_client.incr(key)
            if count == 1:
                await redis_client.expire(key, self.window_seconds)
            if count > limit:
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "RATE_LIMIT_EXCEEDED",
                            "message": "Too many requests. Please retry later.",
                        }
                    },
                    headers={"Retry-After": str(self.window_seconds)},
                )
            return await call_next(request)
        except Exception:
            # Fallback to in-memory sliding window when Redis is unavailable
            now = time.monotonic()
            cutoff = now - self.window_seconds
            recent = [ts for ts in self._hits[key] if ts > cutoff]
            if len(recent) >= limit:
                self._hits[key] = recent
                return JSONResponse(
                    status_code=429,
                    content={
                        "error": {
                            "code": "RATE_LIMIT_EXCEEDED",
                            "message": "Too many requests. Please retry later.",
                        }
                    },
                    headers={"Retry-After": str(self.window_seconds)},
                )

            recent.append(now)
            self._hits[key] = recent
            return await call_next(request)
