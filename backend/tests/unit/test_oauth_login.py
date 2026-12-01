"""Unit tests for Google OIDC and GitHub OAuth 2.0 user authentication."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.core.config import Settings
from kontexa.core.exceptions import AuthenticationError
from kontexa.database.models.users import User
from kontexa.services.auth import AuthService
from kontexa.services.oauth_login import OAuthLoginService, generate_pkce_pair


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        google_client_id="test-google-client-id",
        google_client_secret="test-google-secret",
        github_client_id="test-github-client-id",
        github_client_secret="test-github-secret",
    )


@pytest.fixture
def oauth_service(test_settings: Settings) -> OAuthLoginService:
    db = MagicMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.execute = AsyncMock()
    auth_service = MagicMock(spec=AuthService)
    auth_service.create_session = AsyncMock(
        return_value=("sess_tok_123", "csrf_tok_123", MagicMock())
    )
    return OAuthLoginService(db=db, auth_service=auth_service, settings=test_settings)


class TestOAuthLoginService:
    """Verify Google OIDC and GitHub OAuth login flows and security checks."""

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

    @pytest.mark.asyncio
    async def test_google_callback_creates_user_and_session(
        self, oauth_service: OAuthLoginService
    ) -> None:
        mock_res = MagicMock()
        mock_res.scalar_one_or_none.return_value = None
        oauth_service.db.execute = AsyncMock(return_value=mock_res)

        user, sess_tok, csrf_tok = await oauth_service.handle_google_callback(
            code="mock_google_code",
            state="s1",
            expected_state="s1",
            expected_nonce="n1",
            code_verifier="v1",
        )
        assert user.email == "google.user@example.com"
        assert sess_tok == "sess_tok_123"
        assert csrf_tok == "csrf_tok_123"

    @pytest.mark.asyncio
    async def test_google_callback_rejects_state_mismatch(
        self, oauth_service: OAuthLoginService
    ) -> None:
        with pytest.raises(AuthenticationError, match="Invalid OAuth state"):
            await oauth_service.handle_google_callback(
                code="mock_google_code",
                state="wrong",
                expected_state="expected",
                expected_nonce="n1",
                code_verifier="v1",
            )

    @pytest.mark.asyncio
    async def test_github_callback_links_existing_user(
        self, oauth_service: OAuthLoginService
    ) -> None:
        existing = User(
            id=uuid.uuid4(),
            email="github.user@example.com",
            name="Existing",
            is_active=True,
        )
        mock_res = MagicMock()
        mock_res.scalar_one_or_none.return_value = existing
        oauth_service.db.execute = AsyncMock(return_value=mock_res)

        user, sess_tok, _ = await oauth_service.handle_github_callback(
            code="mock_gh_code",
            state="s2",
            expected_state="s2",
        )
        assert user.id == existing.id
        assert sess_tok == "sess_tok_123"
