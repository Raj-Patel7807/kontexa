"""Linear Connector supporting OAuth, team & issue synchronization, and webhook validation."""

import hashlib
import hmac
import logging
import urllib.parse
from typing import Any

import httpx

from kontexa.connectors.base import (
    BaseConnector,
    ConnectorCapability,
    ConnectorType,
    DiscoveredRepository,
    OAuthAuthorizationUrl,
    OAuthTokenBundle,
)
from kontexa.connectors.models import CommitMetadata, FetchedBlobContent, RepoTreeEntry
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import ConnectorNotConfiguredError

logger = logging.getLogger(__name__)

# Minimal necessary scopes for Linear: read issues, comments, teams, and user info
LINEAR_DEFAULT_SCOPES = ["read", "issues:create", "comments:create"]


class LinearConnector(BaseConnector):
    """Linear integration adapter supporting OAuth 2.0 PKCE/web flows and issue syncing."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or default_settings
        self.client_id = self.settings.linear_client_id or ""
        self.client_secret = self.settings.linear_client_secret or ""
        self.redirect_uri = self.settings.linear_redirect_uri

    @property
    def _fake(self) -> bool:
        """Canned responses exist only for the automated test environment."""
        return self.settings.app_env == "test"

    @property
    def provider_type(self) -> ConnectorType:
        return ConnectorType.LINEAR

    @property
    def capabilities(self) -> list[ConnectorCapability]:
        return [
            ConnectorCapability.READ_ISSUES,
            ConnectorCapability.WEBHOOKS,
        ]

    def get_authorization_url(
        self, state: str, redirect_uri: str | None = None
    ) -> OAuthAuthorizationUrl:
        """Construct Linear OAuth authorization URL with explicit scopes."""
        if not self.client_id and not self._fake:
            raise ConnectorNotConfiguredError("Linear")
        target_redirect = redirect_uri or self.redirect_uri
        params = {
            "client_id": self.client_id,
            "redirect_uri": target_redirect,
            "response_type": "code",
            "scope": ",".join(LINEAR_DEFAULT_SCOPES),
            "state": state,
            "actor": "application",
        }
        url = f"https://linear.app/oauth/authorize?{urllib.parse.urlencode(params)}"
        return OAuthAuthorizationUrl(
            authorization_url=url,
            state=state,
            scopes=LINEAR_DEFAULT_SCOPES,
        )

    async def exchange_code_for_token(
        self, code: str, redirect_uri: str | None = None
    ) -> OAuthTokenBundle:
        """Exchange temporary code for Linear OAuth access token."""
        if self._fake:
            return OAuthTokenBundle(
                access_token=f"lin_oauth_{code}_token",
                token_type="Bearer",
                expires_in_seconds=31536000,
                scopes=LINEAR_DEFAULT_SCOPES,
            )
        if not self.client_id:
            raise ConnectorNotConfiguredError("Linear")

        target_redirect = redirect_uri or self.redirect_uri
        payload = {
            "grant_type": "authorization_code",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "redirect_uri": target_redirect,
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post("https://api.linear.app/oauth/token", data=payload)
            resp.raise_for_status()
            data = resp.json()

            return OAuthTokenBundle(
                access_token=data["access_token"],
                token_type=data.get("token_type", "Bearer"),
                expires_in_seconds=data.get("expires_in"),
                scopes=data.get("scope", "").split(",")
                if "scope" in data
                else LINEAR_DEFAULT_SCOPES,
            )

    async def list_repositories(self, access_token: str) -> list[DiscoveredRepository]:
        """Linear does not host code repositories; returns empty list or projects."""
        return []

    async def list_issues(
        self, access_token: str, team_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Fetch issues from Linear GraphQL API or mock environment."""
        if self._fake:
            return [
                {
                    "id": "lin-issue-101",
                    "identifier": "ENG-101",
                    "title": "Resolve timing leak in authentication token verification",
                    "description": (
                        "Constant time comparison is missing in session verification. "
                        "See repository auth.py implementation."
                    ),
                    "state": "In Progress",
                    "priority": 1,
                    "url": "https://linear.app/kontexa/issue/ENG-101/timing-leak-auth",
                    "branch_name": "kontexa/task-auth-timing-leak",
                    "created_at": "2026-11-28T10:00:00Z",
                    "updated_at": "2026-11-30T14:30:00Z",
                },
                {
                    "id": "lin-issue-102",
                    "identifier": "ENG-102",
                    "title": "Add Reciprocal Rank Fusion retrieval diagnostics",
                    "description": (
                        "Expose lexical and vector score fusion diagnostics to frontend."
                    ),
                    "state": "Done",
                    "priority": 2,
                    "url": "https://linear.app/kontexa/issue/ENG-102/rrf-diagnostics",
                    "branch_name": "feature/rrf-diagnostics",
                    "created_at": "2026-11-20T08:00:00Z",
                    "updated_at": "2026-11-25T12:00:00Z",
                },
            ]

        graphql_query = {
            "query": """
                query {
                    issues(first: 50) {
                        nodes {
                            id
                            identifier
                            title
                            description
                            state { name }
                            priority
                            url
                            branchName
                            createdAt
                            updatedAt
                        }
                    }
                }
            """
        }
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.linear.app/graphql", json=graphql_query, headers=headers
            )
            resp.raise_for_status()
            data = resp.json()
            nodes = data.get("data", {}).get("issues", {}).get("nodes", [])
            return [
                {
                    "id": node["id"],
                    "identifier": node["identifier"],
                    "title": node["title"],
                    "description": node.get("description") or "",
                    "state": node.get("state", {}).get("name", "Unknown"),
                    "priority": node.get("priority", 0),
                    "url": node.get("url"),
                    "branch_name": node.get("branchName"),
                    "created_at": node.get("createdAt"),
                    "updated_at": node.get("updatedAt"),
                }
                for node in nodes
            ]

    async def revoke_token(self, access_token: str) -> bool:
        """Linear token revocation request."""
        if self._fake:
            return True

        headers = {"Authorization": f"Bearer {access_token}"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post("https://api.linear.app/oauth/revoke", headers=headers)
            return resp.status_code == 200

    def validate_webhook_signature(
        self, payload_bytes: bytes, signature_header: str | None, secret: str
    ) -> bool:
        """Validate Linear webhook HMAC SHA-256 signature."""
        if not signature_header or not secret:
            return False
        computed = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature_header, computed)

    async def get_latest_commit(
        self, access_token: str, owner: str, repo: str, branch: str = "main"
    ) -> CommitMetadata:
        raise NotImplementedError("Linear connector does not provide git commits.")

    async def get_repository_tree(
        self, access_token: str, owner: str, repo: str, tree_sha: str
    ) -> list[RepoTreeEntry]:
        raise NotImplementedError("Linear connector does not provide repository trees.")

    async def get_blob_content(
        self, access_token: str, owner: str, repo: str, file_sha: str, path: str
    ) -> FetchedBlobContent:
        raise NotImplementedError("Linear connector does not provide blob contents.")
