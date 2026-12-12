"""Security hardening tests covering log redaction, SSRF, headers, rate limits, and privacy."""

import logging
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kontexa.core.exceptions import PermissionDeniedError
from kontexa.core.logging import SecretRedactionFilter, redact_secrets
from kontexa.core.security import validate_external_url
from kontexa.core.security_middleware import RateLimitMiddleware, SecurityHeadersMiddleware
from kontexa.database.models.users import User
from kontexa.services.privacy import PrivacyService
from kontexa.services.workspaces import WorkspaceService


class TestSecretRedaction:
    """Verify log redaction scrubs tokens, API keys, and passwords."""

    def test_google_keys_and_url_objects_are_redacted(self) -> None:
        import httpx

        key = "AIzaSyA1234567890abcdefghijklmnopqrstuv"
        record = logging.LogRecord(
            "httpx",
            logging.INFO,
            __file__,
            1,
            "HTTP Request: %s %s",
            (
                "POST",
                httpx.URL(f"https://generativelanguage.googleapis.com/x?key={key}"),
            ),
            None,
        )
        SecretRedactionFilter().filter(record)
        assert key not in record.getMessage()
        assert "[REDACTED]" in record.getMessage()
        assert key not in redact_secrets(f"api key {key}")

    def test_redact_secrets_scrubs_tokens_and_keys(self) -> None:
        raw = (
            "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig "
            "github=ghp_1234567890abcdef123456 "
            "openai=sk-1234567890abcdef123456 "
            "linear=lin_oauth_mock_12345 "
            "password=super_secret_pw"
        )
        redacted = redact_secrets(raw)
        assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
        assert "ghp_1234567890abcdef123456" not in redacted
        assert "sk-1234567890abcdef123456" not in redacted
        assert "lin_oauth_mock_12345" not in redacted
        assert "super_secret_pw" not in redacted
        assert "[REDACTED]" in redacted

    def test_secret_redaction_filter_modifies_log_record(self) -> None:
        filt = SecretRedactionFilter()
        record = logging.LogRecord(
            name="kontexa.test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="Using token %s",
            args=("ghp_secret1234567890abcd",),
            exc_info=None,
        )
        assert filt.filter(record) is True
        assert record.args == ("ghp_[REDACTED]",)


class TestSSRFProtection:
    """Verify outbound URL validation blocks internal/metadata/non-HTTP targets."""

    @pytest.mark.parametrize(
        "unsafe_url",
        [
            "file:///etc/passwd",
            "ftp://example.com/file",
            "http://127.0.0.1:8080/admin",
            "http://localhost:5432/",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "http://192.168.1.1/router",
        ],
    )
    def test_blocks_unsafe_urls(self, unsafe_url: str) -> None:
        with pytest.raises(ValueError):
            validate_external_url(unsafe_url)

    def test_allows_valid_https_url(self) -> None:
        url = "https://api.github.com/repos/org/repo"
        assert validate_external_url(url) == url


class TestSecurityMiddleware:
    """Verify HTTP security headers and sliding-window rate limiting."""

    def test_security_headers_attached(self) -> None:
        app = FastAPI()
        app.add_middleware(SecurityHeadersMiddleware, app_env="production")

        @app.get("/ping")
        def ping() -> dict[str, str]:
            return {"status": "ok"}

        client = TestClient(app)
        resp = client.get("/ping")
        assert resp.status_code == 200
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "Strict-Transport-Security" in resp.headers

    def test_rate_limit_enforced(self, redis_unavailable: None) -> None:
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware, default_limit=2, auth_limit=1, window_seconds=60)

        @app.get("/api/test")
        def api_test() -> dict[str, str]:
            return {"status": "ok"}

        client = TestClient(app)
        assert client.get("/api/test").status_code == 200
        assert client.get("/api/test").status_code == 200
        blocked = client.get("/api/test")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers

    def test_session_reads_use_the_general_limit(self, redis_unavailable: None) -> None:
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware, default_limit=5, auth_limit=1, window_seconds=60)

        @app.get("/api/v1/auth/me")
        def me() -> dict[str, str]:
            return {"status": "ok"}

        @app.post("/api/v1/auth/login")
        def login() -> dict[str, str]:
            return {"status": "ok"}

        client = TestClient(app)
        assert [client.get("/api/v1/auth/me").status_code for _ in range(3)] == [200, 200, 200]
        assert client.post("/api/v1/auth/login").status_code == 200
        assert client.post("/api/v1/auth/login").status_code == 429

    def test_rate_limit_uses_redis_counter(self, monkeypatch: pytest.MonkeyPatch) -> None:
        redis = MagicMock()
        redis.incr = AsyncMock(side_effect=[1, 2])
        redis.expire = AsyncMock()
        monkeypatch.setattr("kontexa.database.redis.redis_client", redis)
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware, default_limit=1, window_seconds=60)

        @app.get("/api/test")
        def api_test() -> dict[str, str]:
            return {"status": "ok"}

        client = TestClient(app)
        assert client.get("/api/test").status_code == 200
        assert client.get("/api/test").status_code == 429
        redis.expire.assert_awaited_once()

    def test_failing_handler_runs_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        redis = MagicMock()
        redis.incr = AsyncMock(return_value=1)
        redis.expire = AsyncMock()
        monkeypatch.setattr("kontexa.database.redis.redis_client", redis)
        app = FastAPI()
        app.add_middleware(RateLimitMiddleware)
        calls: list[int] = []

        @app.post("/api/boom")
        def boom() -> None:
            calls.append(1)
            raise RuntimeError("handler failed")

        client = TestClient(app, raise_server_exceptions=False)
        assert client.post("/api/boom").status_code == 500
        assert len(calls) == 1


class TestPrivacyService:
    """Verify workspace data export and purge enforce strict RBAC."""

    @pytest.mark.asyncio
    async def test_export_requires_admin_role(self) -> None:
        db = MagicMock()
        ws_service = MagicMock(spec=WorkspaceService)
        ws_service.require_workspace_access = AsyncMock(
            side_effect=PermissionDeniedError("Requires admin role.")
        )
        service = PrivacyService(db=db, ws_service=ws_service)
        user = User(id=uuid.uuid4(), email="u@example.com", name="User", is_active=True)

        with pytest.raises(PermissionDeniedError, match="Requires admin role"):
            await service.export_workspace_data(workspace_id=uuid.uuid4(), user=user)

    @pytest.mark.asyncio
    async def test_purge_requires_owner_role(self) -> None:
        db = MagicMock()
        ws_service = MagicMock(spec=WorkspaceService)
        ws_service.require_workspace_access = AsyncMock(
            side_effect=PermissionDeniedError("Requires owner role.")
        )
        service = PrivacyService(db=db, ws_service=ws_service)
        user = User(id=uuid.uuid4(), email="u@example.com", name="User", is_active=True)

        with pytest.raises(PermissionDeniedError, match="Requires owner role"):
            await service.purge_workspace_data(workspace_id=uuid.uuid4(), user=user)
