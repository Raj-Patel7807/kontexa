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


_CREDENTIAL_ROUTES = ("/auth/login", "/auth/register")
_OAUTH_PREFIXES = ("/auth/google/", "/auth/github/")


def _is_credential_route(path: str) -> bool:
    """Routes that accept credentials or start sign-in get the strict limit.

    Session reads such as /auth/me and /auth/csrf run on every page load, so they use the
    general API limit; otherwise ordinary browsing would lock a signed-in user out.
    """
    return path.endswith(_CREDENTIAL_ROUTES) or any(p in path for p in _OAUTH_PREFIXES)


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
        is_auth_route = _is_credential_route(request.url.path)
        bucket = "auth" if is_auth_route else "api"
        limit = self.auth_limit if is_auth_route else self.default_limit

        key = f"rl:{client_ip}:{bucket}"
        if await self._count(key) > limit:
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

    async def _count(self, key: str) -> int:
        """Count this request in the window: Redis when reachable, else this process's memory."""
        try:
            from kontexa.database.redis import redis_client

            count = int(await redis_client.incr(key))
            if count == 1:
                await redis_client.expire(key, self.window_seconds)
            return count
        except Exception:
            now = time.monotonic()
            recent = [ts for ts in self._hits[key] if ts > now - self.window_seconds]
            recent.append(now)
            self._hits[key] = recent
            return len(recent)
