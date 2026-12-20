"""The workspace's GitHub grant: OAuth flow, encrypted token storage and client creation."""

import logging
import secrets
import urllib.parse
import uuid

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.config import Settings
from kontexa.core.crypto import decrypt_token, encrypt_token
from kontexa.core.exceptions import ConnectorNotConfiguredError, ValidationError
from kontexa.core.security import read_signed_payload, sign_payload
from kontexa.database.models import AuditLog, GitHubConnection
from kontexa.github.client import GitHubClient

logger = logging.getLogger(__name__)

# `repo` covers reading private code, pushing task branches and opening pull requests.
SCOPES = "repo read:user"
STATE_TTL_SECONDS = 600


class GitHubConnectionService:
    """Creates, reads and removes the GitHub connection of a workspace."""

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def get(self, workspace_id: uuid.UUID) -> GitHubConnection | None:
        stmt = select(GitHubConnection).where(GitHubConnection.workspace_id == workspace_id)
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def token(self, workspace_id: uuid.UUID) -> str | None:
        connection = await self.get(workspace_id)
        if connection is None:
            return None
        try:
            return decrypt_token(connection.encrypted_token, self.settings.connector_encryption_key)
        except ValueError as exc:
            raise ValidationError(
                "The stored GitHub credentials cannot be read. Reconnect GitHub in Settings."
            ) from exc

    async def client(self, workspace_id: uuid.UUID) -> GitHubClient:
        """A client for the workspace; anonymous when GitHub is not connected."""
        return GitHubClient(self.settings, await self.token(workspace_id))

    async def require_client(self, workspace_id: uuid.UUID) -> GitHubClient:
        client = await self.client(workspace_id)
        if not client.authenticated:
            raise ValidationError("Connect GitHub in Settings first.")
        return client

    def authorization_url(self, workspace_id: uuid.UUID, user_id: uuid.UUID) -> str:
        """GitHub consent URL with a signed state bound to this workspace and user."""
        if not self.settings.github_client_id:
            raise ConnectorNotConfiguredError("GitHub")
        state = sign_payload(
            {"ws": str(workspace_id), "user": str(user_id), "nonce": secrets.token_urlsafe(16)},
            self.settings.csrf_secret,
            STATE_TTL_SECONDS,
        )
        params = {
            "client_id": self.settings.github_client_id,
            "redirect_uri": self.settings.github_redirect_uri,
            "scope": SCOPES,
            "state": state,
        }
        query = urllib.parse.urlencode(params)
        return f"{self.settings.github_base_url}/login/oauth/authorize?{query}"

    async def connect(
        self, workspace_id: uuid.UUID, user_id: uuid.UUID, code: str, state: str
    ) -> GitHubConnection:
        """Exchange the OAuth code and store the token encrypted."""
        data = read_signed_payload(state, self.settings.csrf_secret)
        if not data or data.get("ws") != str(workspace_id) or data.get("user") != str(user_id):
            raise ValidationError("The GitHub authorization expired. Connect again.")
        token, scopes = await self._exchange(code)
        login = str((await GitHubClient(self.settings, token).get_user())["login"])

        connection = await self.get(workspace_id)
        if connection is None:
            connection = GitHubConnection(workspace_id=workspace_id)
            self.db.add(connection)
        connection.connected_by = user_id
        connection.account_login = login
        connection.encrypted_token = encrypt_token(token, self.settings.connector_encryption_key)
        connection.scopes = scopes
        self._audit(workspace_id, user_id, "github.connected", {"account": login})
        await self.db.flush()
        return connection

    async def _exchange(self, code: str) -> tuple[str, list[str]]:
        payload = {
            "client_id": self.settings.github_client_id or "",
            "client_secret": self.settings.github_client_secret or "",
            "code": code,
            "redirect_uri": self.settings.github_redirect_uri,
        }
        url = f"{self.settings.github_base_url}/login/oauth/access_token"
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, json=payload, headers={"Accept": "application/json"})
        data = response.json() if response.is_success else {}
        if not data.get("access_token"):
            raise ValidationError("GitHub rejected the authorization code. Connect again.")
        return str(data["access_token"]), [s for s in data.get("scope", "").split(",") if s]

    async def disconnect(self, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Delete the stored token and revoke the grant on GitHub when possible."""
        connection = await self.get(workspace_id)
        if connection is None:
            return
        try:
            await self._revoke(
                decrypt_token(connection.encrypted_token, self.settings.connector_encryption_key)
            )
        except (ValueError, httpx.HTTPError) as exc:
            # The local copy is deleted regardless; the user can also revoke it on GitHub.
            logger.warning("GitHub token revocation failed: %s", type(exc).__name__)
        self._audit(
            workspace_id, user_id, "github.disconnected", {"account": connection.account_login}
        )
        await self.db.execute(delete(GitHubConnection).where(GitHubConnection.id == connection.id))

    async def _revoke(self, token: str) -> None:
        client_id = self.settings.github_client_id
        if not client_id or not self.settings.github_client_secret:
            return
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.request(
                "DELETE",
                f"{self.settings.github_api_base}/applications/{client_id}/token",
                json={"access_token": token},
                auth=(client_id, self.settings.github_client_secret),
            )
            if response.status_code not in (204, 404, 422):
                response.raise_for_status()

    def _audit(
        self, workspace_id: uuid.UUID, user_id: uuid.UUID, action: str, changes: dict
    ) -> None:
        self.db.add(
            AuditLog(workspace_id=workspace_id, user_id=user_id, action=action, changes=changes)
        )
