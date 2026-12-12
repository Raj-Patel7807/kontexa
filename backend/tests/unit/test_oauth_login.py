"""Unit tests for Google OIDC and GitHub OAuth 2.0 user authentication."""

import base64
import json
import time
import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient

from kontexa.api.deps import get_oauth_login_service
from kontexa.core.config import Settings
from kontexa.core.exceptions import AuthenticationError
from kontexa.database.models.users import User
from kontexa.main import create_app
from kontexa.services.auth import AuthService
from kontexa.services.oauth_login import (
    OAuthLoginService,
    generate_pkce_pair,
    read_oauth_transaction,
    sign_oauth_transaction,
    verify_google_id_token,
)

CLIENT_ID = "test-google-client-id"
SECRET = "test-secret"
PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _jwk(kid: str = "k1", key: rsa.RSAPrivateKey = PRIVATE_KEY) -> dict[str, str]:
    numbers = key.public_key().public_numbers()
    return {
        "kid": kid,
        "kty": "RSA",
        "alg": "RS256",
        "n": _b64(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")),
        "e": _b64(numbers.e.to_bytes(3, "big")),
    }


def _id_token(
    key: rsa.RSAPrivateKey = PRIVATE_KEY, kid: str = "k1", alg: str = "RS256", **overrides: Any
) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "exp": now + 300,
        "iat": now,
        "nonce": "n1",
        "email": "Google.User@Example.com",
        "email_verified": True,
        "name": "Google User",
    }
    claims.update(overrides)
    header = _b64(json.dumps({"alg": alg, "kid": kid}).encode())
    payload = _b64(json.dumps(claims).encode())
    signature = key.sign(f"{header}.{payload}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64(signature)}"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        google_client_id=CLIENT_ID,
        google_client_secret="test-google-secret",
        github_client_id="test-github-client-id",
        github_client_secret="test-github-secret",
    )


@pytest.fixture
def oauth_service(test_settings: Settings) -> OAuthLoginService:
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    no_user = MagicMock()
    no_user.scalar_one_or_none.return_value = None
    db.execute = AsyncMock(return_value=no_user)
    auth_service = MagicMock(spec=AuthService)
    auth_service.create_session = AsyncMock(
        return_value=("sess_tok_123", "csrf_tok_123", MagicMock())
    )
    return OAuthLoginService(db=db, auth_service=auth_service, settings=test_settings)


class TestGoogleIdTokenVerification:
    def test_valid_token_is_accepted(self) -> None:
        claims = verify_google_id_token(_id_token(), [_jwk()], CLIENT_ID, "n1")
        assert claims["email_verified"] is True

    def test_tampered_payload_is_rejected(self) -> None:
        header, _, sig = _id_token().split(".")
        forged = _b64(json.dumps({"email": "attacker@example.com"}).encode())
        with pytest.raises(AuthenticationError, match="signature"):
            verify_google_id_token(f"{header}.{forged}.{sig}", [_jwk()], CLIENT_ID, "n1")

    def test_token_signed_by_other_key_is_rejected(self) -> None:
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with pytest.raises(AuthenticationError, match="signature"):
            verify_google_id_token(_id_token(key=other), [_jwk()], CLIENT_ID, "n1")

    def test_unknown_kid_and_non_rs256_are_rejected(self) -> None:
        with pytest.raises(AuthenticationError, match="Unknown"):
            verify_google_id_token(_id_token(kid="other"), [_jwk()], CLIENT_ID, "n1")
        with pytest.raises(AuthenticationError, match="algorithm"):
            verify_google_id_token(_id_token(alg="none"), [_jwk()], CLIENT_ID, "n1")

    @pytest.mark.parametrize(
        ("overrides", "message"),
        [
            ({"iss": "https://evil.example"}, "issuer"),
            ({"aud": "someone-else"}, "audience"),
            ({"exp": int(time.time()) - 3600}, "expired"),
            ({"nonce": "other"}, "nonce"),
            ({"email_verified": False}, "not verified"),
        ],
    )
    def test_bad_claims_are_rejected(self, overrides: dict[str, Any], message: str) -> None:
        with pytest.raises(AuthenticationError, match=message):
            verify_google_id_token(_id_token(**overrides), [_jwk()], CLIENT_ID, "n1")


class TestOAuthTransactionCookie:
    def test_round_trip(self) -> None:
        value = sign_oauth_transaction({"provider": "google", "state": "s1"}, SECRET)
        assert read_oauth_transaction(value, SECRET, "google")["state"] == "s1"

    def test_tampered_or_missing_or_wrong_provider_is_rejected(self) -> None:
        value = sign_oauth_transaction({"provider": "google", "state": "s1"}, SECRET)
        payload, sig = value.rsplit(".", 1)
        forged = _b64(json.dumps({"provider": "google", "state": "x", "exp": 2**40}).encode())
        for bad in (None, "", f"{forged}.{sig}", f"{payload}.AAAA"):
            with pytest.raises(AuthenticationError):
                read_oauth_transaction(bad, SECRET, "google")
        with pytest.raises(AuthenticationError):
            read_oauth_transaction(value, "other-secret", "google")
        with pytest.raises(AuthenticationError):
            read_oauth_transaction(value, SECRET, "github")

    def test_expired_is_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        value = sign_oauth_transaction({"provider": "github", "state": "s1"}, SECRET)
        monkeypatch.setattr(time, "time", lambda: 2**40)
        with pytest.raises(AuthenticationError, match="expired"):
            read_oauth_transaction(value, SECRET, "github")


class TestOAuthLoginService:
    def test_google_auth_url_includes_pkce_and_nonce(
        self, oauth_service: OAuthLoginService
    ) -> None:
        verifier, challenge = generate_pkce_pair()
        assert len(verifier) > 20
        url = oauth_service.get_google_auth_url(
            state="state123", nonce="nonce123", code_challenge=challenge
        )
        assert "accounts.google.com/o/oauth2/v2/auth" in url
        assert "state=state123" in url
        assert "nonce=nonce123" in url
        assert f"code_challenge={challenge}" in url
        assert "code_challenge_method=S256" in url

    def test_github_auth_url_includes_minimal_scopes(
        self, oauth_service: OAuthLoginService
    ) -> None:
        url = oauth_service.get_github_auth_url(state="gh_state_123")
        assert "github.com/login/oauth/authorize" in url
        assert "state=gh_state_123" in url
        assert "read%3Auser" in url

    def test_unconfigured_provider_is_refused(self, oauth_service: OAuthLoginService) -> None:
        oauth_service.settings.github_client_id = None
        with pytest.raises(AuthenticationError, match="not configured"):
            oauth_service.get_github_auth_url(state="s")

    async def test_google_callback_verifies_token_and_creates_session(
        self, oauth_service: OAuthLoginService
    ) -> None:
        oauth_service._exchange_google_code = AsyncMock(return_value=_id_token())  # type: ignore[method-assign]
        oauth_service._get_google_jwks = AsyncMock(return_value=[_jwk()])  # type: ignore[method-assign]
        tx = {"state": "s1", "nonce": "n1", "code_verifier": "v1"}

        user, sess_tok, csrf_tok = await oauth_service.handle_google_callback(
            code="auth-code", state="s1", transaction=tx
        )
        assert user.email == "google.user@example.com"
        assert sess_tok == "sess_tok_123"
        assert csrf_tok == "csrf_tok_123"
        oauth_service._exchange_google_code.assert_awaited_once_with("auth-code", "v1")

    async def test_google_callback_rejects_state_mismatch(
        self, oauth_service: OAuthLoginService
    ) -> None:
        oauth_service._exchange_google_code = AsyncMock()  # type: ignore[method-assign]
        with pytest.raises(AuthenticationError, match="Invalid OAuth state"):
            await oauth_service.handle_google_callback(
                code="auth-code",
                state="wrong",
                transaction={"state": "expected", "nonce": "n1", "code_verifier": "v1"},
            )
        oauth_service._exchange_google_code.assert_not_awaited()

    async def test_mock_prefixed_code_gets_no_special_treatment(
        self, oauth_service: OAuthLoginService
    ) -> None:
        """Regression: codes starting with 'mock_' used to skip the provider entirely."""
        oauth_service._exchange_google_code = AsyncMock(  # type: ignore[method-assign]
            side_effect=AuthenticationError("Google rejected the authorization code.")
        )
        with pytest.raises(AuthenticationError, match="rejected"):
            await oauth_service.handle_google_callback(
                code="mock_google_code",
                state="s1",
                transaction={"state": "s1", "nonce": "n1", "code_verifier": "v1"},
            )

    async def test_github_callback_links_existing_user(
        self, oauth_service: OAuthLoginService
    ) -> None:
        existing = User(
            id=uuid.uuid4(), email="github.user@example.com", name="Existing", is_active=True
        )
        found = MagicMock()
        found.scalar_one_or_none.return_value = existing
        oauth_service.db.execute = AsyncMock(return_value=found)
        oauth_service._fetch_github_identity = AsyncMock(  # type: ignore[method-assign]
            return_value=("github.user@example.com", "GH", None)
        )

        user, sess_tok, _ = await oauth_service.handle_github_callback(
            code="gh-code", state="s2", transaction={"state": "s2"}
        )
        assert user.id == existing.id
        assert sess_tok == "sess_tok_123"


class TestOAuthRoutes:
    """The server, not the browser, holds state/nonce/verifier between init and callback."""

    def _client(self, test_settings: Settings, service: OAuthLoginService) -> TestClient:
        app = create_app(test_settings)
        app.dependency_overrides[get_oauth_login_service] = lambda: service
        return TestClient(app)

    def test_init_sets_httponly_tx_cookie_and_hides_secrets(
        self, test_settings: Settings, oauth_service: OAuthLoginService
    ) -> None:
        client = self._client(test_settings, oauth_service)
        res = client.get("/api/v1/auth/google/init")
        assert res.status_code == 200
        assert set(res.json()) == {"authorization_url"}
        cookie = res.headers["set-cookie"]
        assert "kontexa_oauth_tx=" in cookie
        assert "HttpOnly" in cookie

    def test_callback_without_tx_cookie_is_rejected(
        self, test_settings: Settings, oauth_service: OAuthLoginService
    ) -> None:
        client = self._client(test_settings, oauth_service)
        res = client.post("/api/v1/auth/github/callback?code=c&state=s")
        assert res.status_code == 401

    def test_github_round_trip_uses_cookie_state(
        self, test_settings: Settings, oauth_service: OAuthLoginService
    ) -> None:
        oauth_service._fetch_github_identity = AsyncMock(  # type: ignore[method-assign]
            return_value=("dev@example.com", "Dev", None)
        )
        found = MagicMock()
        found.scalar_one_or_none.return_value = User(
            id=uuid.uuid4(),
            email="dev@example.com",
            name="Dev",
            is_active=True,
            created_at=datetime.now(UTC),
        )
        oauth_service.db.execute = AsyncMock(return_value=found)
        client = self._client(test_settings, oauth_service)
        client.get("/api/v1/auth/github/init")

        bad = client.post("/api/v1/auth/github/callback?code=c&state=forged")
        assert bad.status_code == 401

        client.get("/api/v1/auth/github/init")
        tx = read_oauth_transaction(
            client.cookies.get("kontexa_oauth_tx"), test_settings.csrf_secret, "github"
        )
        ok = client.post(f"/api/v1/auth/github/callback?code=c&state={tx['state']}")
        assert ok.status_code == 200
        assert ok.json()["user"]["email"] == "dev@example.com"
