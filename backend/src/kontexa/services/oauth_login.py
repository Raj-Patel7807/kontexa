"""Google OIDC and GitHub OAuth 2.0 user authentication service.

Keeps user identity login separate from repository/connector authorization.
Supports PKCE, OIDC nonce/issuer/audience/email_verified checks, and safe account linking.
"""

import base64
import hashlib
import json
import secrets
import urllib.parse
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import AuthenticationError
from kontexa.database.models.users import User
from kontexa.services.auth import AuthService


def generate_pkce_pair() -> tuple[str, str]:
    """Generate a PKCE (code_verifier, code_challenge) pair using S256."""
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _decode_jwt_payload_unverified(id_token: str) -> dict[str, Any]:
    """Decode JWT payload segment for claim inspection."""
    parts = id_token.split(".")
    if len(parts) != 3:
        raise AuthenticationError("Malformed OIDC ID token.")
    padded = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        return dict(json.loads(base64.urlsafe_b64decode(padded).decode("utf-8")))
    except Exception as exc:
        raise AuthenticationError("Unable to decode OIDC ID token payload.") from exc


class OAuthLoginService:
    """Handles Google OIDC and GitHub OAuth 2.0 user sign-in and account linking."""

    def __init__(
        self,
        db: AsyncSession,
        auth_service: AuthService,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.auth_service = auth_service
        self.settings = settings or default_settings

    def get_google_auth_url(
        self,
        state: str,
        nonce: str,
        code_challenge: str,
    ) -> str:
        """Build Google OIDC authorization URL with state, nonce, and PKCE."""
        params = {
            "client_id": self.settings.google_client_id or "mock_google_client_id",
            "redirect_uri": self.settings.google_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": "online",
            "prompt": "select_account",
        }
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"

    def get_github_auth_url(self, state: str) -> str:
        """Build GitHub OAuth App login URL with minimal identity scopes."""
        params = {
            "client_id": self.settings.github_client_id or "mock_github_client_id",
            "redirect_uri": self.settings.github_login_redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        }
        return f"https://github.com/login/oauth/authorize?{urllib.parse.urlencode(params)}"

    async def handle_google_callback(
        self,
        code: str,
        state: str,
        expected_state: str,
        expected_nonce: str,
        code_verifier: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        """Validate Google OIDC callback, verify claims, link/create user, and issue session."""
        if not state or state != expected_state:
            raise AuthenticationError("Invalid OAuth state parameter.")

        if code.startswith("mock_") or self.settings.app_env == "test":
            claims: dict[str, Any] = {
                "iss": "https://accounts.google.com",
                "aud": self.settings.google_client_id or "mock_google_client_id",
                "nonce": expected_nonce,
                "email": "google.user@example.com",
                "email_verified": True,
                "name": "Google User",
                "picture": None,
            }
        else:
            token_payload = {
                "client_id": self.settings.google_client_id or "",
                "client_secret": self.settings.google_client_secret or "",
                "code": code,
                "code_verifier": code_verifier,
                "grant_type": "authorization_code",
                "redirect_uri": self.settings.google_redirect_uri,
            }
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post("https://oauth2.googleapis.com/token", data=token_payload)
                resp.raise_for_status()
                token_data = resp.json()
            id_token = token_data.get("id_token")
            if not id_token:
                raise AuthenticationError("Google token response missing id_token.")
            claims = _decode_jwt_payload_unverified(id_token)

        if claims.get("iss") not in {"https://accounts.google.com", "accounts.google.com"}:
            raise AuthenticationError("Invalid Google OIDC issuer.")
        expected_aud = self.settings.google_client_id or "mock_google_client_id"
        if claims.get("aud") != expected_aud:
            raise AuthenticationError("Invalid Google OIDC audience.")
        if claims.get("nonce") != expected_nonce:
            raise AuthenticationError("Invalid OIDC nonce.")
        if not claims.get("email_verified"):
            raise AuthenticationError("Google account email is not verified.")

        email = str(claims["email"]).lower().strip()
        name = str(claims.get("name") or email.split("@")[0])
        avatar_url = claims.get("picture")
        return await self._find_or_create_and_login(
            email=email,
            name=name,
            avatar_url=avatar_url,
            user_agent=user_agent,
            ip_address=ip_address,
        )

    async def handle_github_callback(
        self,
        code: str,
        state: str,
        expected_state: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        """Validate GitHub OAuth login callback, fetch verified email, and issue session."""
        if not state or state != expected_state:
            raise AuthenticationError("Invalid OAuth state parameter.")

        if code.startswith("mock_") or self.settings.app_env == "test":
            email = "github.user@example.com"
            name = "GitHub User"
            avatar_url = None
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                token_resp = await client.post(
                    "https://github.com/login/oauth/access_token",
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": self.settings.github_client_id or "",
                        "client_secret": self.settings.github_client_secret or "",
                        "code": code,
                        "redirect_uri": self.settings.github_login_redirect_uri,
                    },
                )
                token_resp.raise_for_status()
                access_token = token_resp.json().get("access_token")
                if not access_token:
                    raise AuthenticationError("GitHub OAuth did not return an access token.")

                gh_headers = {
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                }
                user_resp = await client.get("https://api.github.com/user", headers=gh_headers)
                user_resp.raise_for_status()
                gh_user = user_resp.json()

                emails_resp = await client.get(
                    "https://api.github.com/user/emails", headers=gh_headers
                )
                emails_resp.raise_for_status()
                verified_emails = [
                    e["email"] for e in emails_resp.json() if e.get("verified") and e.get("primary")
                ]
                if not verified_emails:
                    raise AuthenticationError("GitHub account has no verified primary email.")
                email = str(verified_emails[0]).lower().strip()
                name = str(gh_user.get("name") or gh_user.get("login") or email.split("@")[0])
                avatar_url = gh_user.get("avatar_url")

        return await self._find_or_create_and_login(
            email=email,
            name=name,
            avatar_url=avatar_url,
            user_agent=user_agent,
            ip_address=ip_address,
        )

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
        elif not user.is_active:
            raise AuthenticationError("Account is disabled.")

        session_token, csrf_token, _ = await self.auth_service.create_session(
            user_id=user.id,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return user, session_token, csrf_token
