"""Google OIDC and GitHub OAuth 2.0 user authentication service.

Keeps user identity login separate from repository/connector authorization.
Supports PKCE, OIDC nonce/issuer/audience/email_verified checks, and safe account linking.
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
import urllib.parse
from typing import Any

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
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


GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
OAUTH_TX_TTL_SECONDS = 600
CLOCK_SKEW_SECONDS = 60

_jwks_cache: dict[str, Any] = {"keys": [], "fetched_at": 0.0}
JWKS_CACHE_SECONDS = 3600


def _b64url_decode(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def sign_oauth_transaction(data: dict[str, str], secret: str) -> str:
    """Serialize OAuth state/nonce/verifier into a signed, expiring cookie value."""
    payload = _b64url_encode(
        json.dumps({**data, "exp": int(time.time()) + OAUTH_TX_TTL_SECONDS}).encode("utf-8")
    )
    sig = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    return f"{payload}.{_b64url_encode(sig)}"


def read_oauth_transaction(value: str | None, secret: str, provider: str) -> dict[str, Any]:
    """Validate the signed OAuth transaction cookie and return its contents."""
    if not value or "." not in value:
        raise AuthenticationError("Sign-in session expired. Please start again.")
    payload, sig = value.rsplit(".", 1)
    expected = hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest()
    try:
        valid = hmac.compare_digest(expected, _b64url_decode(sig))
        data = dict(json.loads(_b64url_decode(payload)))
    except (ValueError, json.JSONDecodeError):
        valid = False
    if not valid:
        raise AuthenticationError("Invalid sign-in session.")
    if data.get("provider") != provider or int(data.get("exp", 0)) < time.time():
        raise AuthenticationError("Sign-in session expired. Please start again.")
    return data


def verify_google_id_token(
    id_token: str,
    jwks: list[dict[str, Any]],
    client_id: str,
    nonce: str,
) -> dict[str, Any]:
    """Verify an ID token's RS256 signature against Google's keys, then its claims."""
    parts = id_token.split(".")
    if len(parts) != 3:
        raise AuthenticationError("Malformed OIDC ID token.")
    try:
        header = json.loads(_b64url_decode(parts[0]))
        claims = dict(json.loads(_b64url_decode(parts[1])))
        signature = _b64url_decode(parts[2])
    except (ValueError, json.JSONDecodeError) as exc:
        raise AuthenticationError("Unable to decode OIDC ID token.") from exc

    if header.get("alg") != "RS256":
        raise AuthenticationError("Unsupported OIDC ID token algorithm.")
    jwk = next((k for k in jwks if k.get("kid") == header.get("kid")), None)
    if jwk is None:
        raise AuthenticationError("Unknown OIDC signing key.")

    public_key = rsa.RSAPublicNumbers(
        int.from_bytes(_b64url_decode(jwk["e"]), "big"),
        int.from_bytes(_b64url_decode(jwk["n"]), "big"),
    ).public_key()
    try:
        public_key.verify(
            signature,
            f"{parts[0]}.{parts[1]}".encode("ascii"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except InvalidSignature as exc:
        raise AuthenticationError("Invalid OIDC ID token signature.") from exc

    now = time.time()
    if claims.get("iss") not in GOOGLE_ISSUERS:
        raise AuthenticationError("Invalid Google OIDC issuer.")
    if claims.get("aud") != client_id:
        raise AuthenticationError("Invalid Google OIDC audience.")
    if float(claims.get("exp", 0)) < now - CLOCK_SKEW_SECONDS:
        raise AuthenticationError("Google ID token has expired.")
    if float(claims.get("iat", 0)) > now + CLOCK_SKEW_SECONDS:
        raise AuthenticationError("Google ID token issued in the future.")
    if not nonce or claims.get("nonce") != nonce:
        raise AuthenticationError("Invalid OIDC nonce.")
    if not claims.get("email_verified"):
        raise AuthenticationError("Google account email is not verified.")
    return claims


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

    @staticmethod
    def _require(value: str | None, provider: str) -> str:
        if not value:
            raise AuthenticationError(f"{provider} sign-in is not configured.")
        return value

    def get_google_auth_url(
        self,
        state: str,
        nonce: str,
        code_challenge: str,
    ) -> str:
        """Build Google OIDC authorization URL with state, nonce, and PKCE."""
        params = {
            "client_id": self._require(self.settings.google_client_id, "Google"),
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
            "client_id": self._require(self.settings.github_client_id, "GitHub"),
            "redirect_uri": self.settings.github_login_redirect_uri,
            "scope": "read:user user:email",
            "state": state,
        }
        return f"https://github.com/login/oauth/authorize?{urllib.parse.urlencode(params)}"

    async def handle_google_callback(
        self,
        code: str,
        state: str,
        transaction: dict[str, Any],
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        """Validate Google OIDC callback, verify the ID token, link/create user, issue session."""
        if not state or not hmac.compare_digest(state, str(transaction.get("state", ""))):
            raise AuthenticationError("Invalid OAuth state parameter.")
        client_id = self._require(self.settings.google_client_id, "Google")

        id_token = await self._exchange_google_code(code, str(transaction["code_verifier"]))
        claims = verify_google_id_token(
            id_token,
            await self._get_google_jwks(),
            client_id=client_id,
            nonce=str(transaction.get("nonce", "")),
        )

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

    async def _exchange_google_code(self, code: str, code_verifier: str) -> str:
        """Exchange the authorization code for an ID token at Google's token endpoint."""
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
        if resp.status_code != 200:
            raise AuthenticationError("Google rejected the authorization code.")
        id_token = resp.json().get("id_token")
        if not id_token:
            raise AuthenticationError("Google token response missing id_token.")
        return str(id_token)

    async def _get_google_jwks(self) -> list[dict[str, Any]]:
        """Return Google's signing keys, cached in-process for an hour."""
        if time.time() - _jwks_cache["fetched_at"] < JWKS_CACHE_SECONDS and _jwks_cache["keys"]:
            return list(_jwks_cache["keys"])
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(GOOGLE_JWKS_URL)
        if resp.status_code != 200:
            raise AuthenticationError("Unable to fetch Google signing keys.")
        _jwks_cache["keys"] = resp.json().get("keys", [])
        _jwks_cache["fetched_at"] = time.time()
        return list(_jwks_cache["keys"])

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

        email, name, avatar_url = await self._fetch_github_identity(code)
        return await self._find_or_create_and_login(
            email=email,
            name=name,
            avatar_url=avatar_url,
            user_agent=user_agent,
            ip_address=ip_address,
        )

    async def _fetch_github_identity(self, code: str) -> tuple[str, str, str | None]:
        """Exchange the code and return the user's verified primary email, name and avatar."""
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
            access_token = token_resp.json().get("access_token") if token_resp.is_success else None
            if not access_token:
                raise AuthenticationError("GitHub rejected the authorization code.")

            gh_headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
            }
            user_resp = await client.get("https://api.github.com/user", headers=gh_headers)
            emails_resp = await client.get("https://api.github.com/user/emails", headers=gh_headers)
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
        elif not user.is_active:
            raise AuthenticationError("Account is disabled.")

        session_token, csrf_token, _ = await self.auth_service.create_session(
            user_id=user.id,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return user, session_token, csrf_token
