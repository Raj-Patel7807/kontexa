"""GitHub OAuth sign-in with PKCE, signed state and account linking by verified email.

Signing in only reads the user's identity. Repository access is a separate grant, see
kontexa.github.connection.
"""

import base64
import hashlib
import hmac
import secrets
import urllib.parse
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import AuthenticationError
from kontexa.core.security import read_signed_payload, sign_payload
from kontexa.database.models.users import User
from kontexa.services.auth import AuthService
from kontexa.services.workspaces import create_personal_workspace


def generate_pkce_pair() -> tuple[str, str]:
    """Generate a PKCE (code_verifier, code_challenge) pair using S256."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


OAUTH_TX_TTL_SECONDS = 600


def sign_oauth_transaction(data: dict[str, str], secret: str) -> str:
    """Serialize OAuth state/nonce/verifier into a signed, expiring cookie value."""
    return sign_payload(data, secret, OAUTH_TX_TTL_SECONDS)


def read_oauth_transaction(value: str | None, secret: str, provider: str) -> dict[str, Any]:
    """Validate the signed OAuth transaction cookie and return its contents."""
    data = read_signed_payload(value, secret)
    if data is None or data.get("provider") != provider:
        raise AuthenticationError("Sign-in session expired or invalid. Please start again.")
    return data


class OAuthLoginService:
    """Handles GitHub OAuth sign-in and account linking."""

    def __init__(
        self,
        db: AsyncSession,
        auth_service: AuthService,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.auth_service = auth_service
        self.settings = settings or default_settings

    @staticmethod
    def _require(value: str | None, provider: str) -> str:
        if not value:
            raise AuthenticationError(f"{provider} sign-in is not configured.")
        return value

    def get_github_auth_url(self, state: str, code_challenge: str) -> str:
        """Build GitHub OAuth App login URL with minimal identity scopes."""
        params = {
            "client_id": self._require(self.settings.github_client_id, "GitHub"),
            "redirect_uri": self.settings.github_login_redirect_uri,
            "scope": "read:user user:email",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return (
            f"{self.settings.github_base_url}/login/oauth/authorize?"
            f"{urllib.parse.urlencode(params)}"
        )

    async def handle_github_callback(
        self,
        code: str,
        state: str,
        transaction: dict[str, Any],
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        """Validate GitHub OAuth login callback, fetch verified email, and issue session."""
        if not state or not hmac.compare_digest(state, str(transaction.get("state", ""))):
            raise AuthenticationError("Invalid OAuth state parameter.")
        self._require(self.settings.github_client_id, "GitHub")

        email, name, avatar_url = await self._fetch_github_identity(
            code, str(transaction.get("code_verifier", ""))
        )
        return await self._find_or_create_and_login(
            email=email,
            name=name,
            avatar_url=avatar_url,
            user_agent=user_agent,
            ip_address=ip_address,
        )

    async def _fetch_github_identity(
        self, code: str, code_verifier: str
    ) -> tuple[str, str, str | None]:
        """Exchange the code and return the user's verified primary email, name and avatar."""
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(
                f"{self.settings.github_base_url}/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": self.settings.github_client_id or "",
                    "client_secret": self.settings.github_client_secret or "",
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": self.settings.github_login_redirect_uri,
                },
            )
            access_token = token_resp.json().get("access_token") if token_resp.is_success else None
            if not access_token:
                raise AuthenticationError("GitHub rejected the authorization code.")

            gh_headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            }
            api = self.settings.github_api_base
            user_resp = await client.get(f"{api}/user", headers=gh_headers)
            emails_resp = await client.get(f"{api}/user/emails", headers=gh_headers)
            if not (user_resp.is_success and emails_resp.is_success):
                raise AuthenticationError("Unable to read the GitHub account profile.")

        gh_user = user_resp.json()
        verified_emails = [
            e["email"] for e in emails_resp.json() if e.get("verified") and e.get("primary")
        ]
        if not verified_emails:
            raise AuthenticationError("GitHub account has no verified primary email.")
        email = str(verified_emails[0]).lower().strip()
        name = str(gh_user.get("name") or gh_user.get("login") or email.split("@")[0])
        return email, name, gh_user.get("avatar_url")

    async def _find_or_create_and_login(
        self,
        email: str,
        name: str,
        avatar_url: str | None,
        user_agent: str | None,
        ip_address: str | None,
    ) -> tuple[User, str, str]:
        """Link to an existing active user by verified email or create a new user."""
        stmt = select(User).where(User.email == email, User.deleted_at.is_(None))
        user = (await self.db.execute(stmt)).scalar_one_or_none()
        if not user:
            user = User(
                email=email,
                name=name,
                password_hash=None,
                avatar_url=avatar_url,
                is_active=True,
            )
            self.db.add(user)
            await self.db.flush()
            await create_personal_workspace(self.db, user)
        elif not user.is_active:
            raise AuthenticationError("Account is disabled.")

        session_token, csrf_token, _ = await self.auth_service.create_session(
            user_id=user.id,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return user, session_token, csrf_token
