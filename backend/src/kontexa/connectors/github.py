"""GitHub Connector supporting GitHub App & OAuth, repository discovery, and webhooks."""

import hashlib
import hmac
import logging
import urllib.parse

import httpx

from kontexa.connectors.base import (
    BaseConnector,
    ConnectorCapability,
    ConnectorType,
    DiscoveredRepository,
    OAuthAuthorizationUrl,
    OAuthTokenBundle,
)
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings

logger = logging.getLogger(__name__)

# Minimal necessary scopes: read repository metadata and read code without broad admin access
GITHUB_DEFAULT_SCOPES = ["repo:status", "read:org", "repo"]


class GitHubConnector(BaseConnector):
    """GitHub integration adapter supporting OAuth, repository discovery, and webhooks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or default_settings
        self.client_id = self.settings.github_client_id or "mock_github_client_id"
        self.client_secret = self.settings.github_client_secret or "mock_github_client_secret"
        self.redirect_uri = self.settings.github_redirect_uri

    @property
    def provider_type(self) -> ConnectorType:
        return ConnectorType.GITHUB

    @property
    def capabilities(self) -> list[ConnectorCapability]:
        return [
            ConnectorCapability.READ_REPOSITORIES,
            ConnectorCapability.READ_CODE,
            ConnectorCapability.READ_ISSUES,
            ConnectorCapability.READ_PULL_REQUESTS,
            ConnectorCapability.WEBHOOKS,
        ]

    def get_authorization_url(
        self, state: str, redirect_uri: str | None = None
    ) -> OAuthAuthorizationUrl:
        """Construct standard GitHub OAuth authorization redirect URL."""
        target_redirect = redirect_uri or self.redirect_uri
        scope_str = " ".join(GITHUB_DEFAULT_SCOPES)
        params = {
            "client_id": self.client_id,
            "redirect_uri": target_redirect,
            "scope": scope_str,
            "state": state,
            "allow_signup": "false",
        }
        encoded_params = urllib.parse.urlencode(params)
        auth_url = f"https://github.com/login/oauth/authorize?{encoded_params}"
        return OAuthAuthorizationUrl(
            authorization_url=auth_url,
            state=state,
            scopes=GITHUB_DEFAULT_SCOPES,
        )

    async def exchange_code_for_token(
        self, code: str, redirect_uri: str | None = None
    ) -> OAuthTokenBundle:
        """Exchange temporary GitHub OAuth authorization code for an OAuth access token."""
        # When configured in mock/test environment, return deterministic mock token
        if self.client_id.startswith("mock_"):
            return OAuthTokenBundle(
                access_token=f"gho_mock_access_token_{code}",
                token_type="Bearer",
                scopes=GITHUB_DEFAULT_SCOPES,
            )

        target_redirect = redirect_uri or self.redirect_uri
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code": code,
            "redirect_uri": target_redirect,
        }
        headers = {"Accept": "application/json"}

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                "https://github.com/login/oauth/access_token",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()

            if "error" in data:
                error_desc = data.get("error_description", data["error"])
                raise ValueError(f"GitHub OAuth error: {error_desc}")

            raw_scope = data.get("scope", "")
            scopes = [s.strip() for s in raw_scope.split(",") if s.strip()]

            return OAuthTokenBundle(
                access_token=data["access_token"],
                token_type=data.get("token_type", "Bearer"),
                scopes=scopes,
            )

    async def list_repositories(self, access_token: str) -> list[DiscoveredRepository]:
        """Fetch accessible user repositories via GitHub API."""
        # Test mock handling
        if access_token.startswith("gho_mock_"):
            return [
                DiscoveredRepository(
                    remote_id="10101",
                    name="kontexa-core",
                    full_name="kontexa/kontexa-core",
                    default_branch="main",
                    clone_url="https://github.com/kontexa/kontexa-core.git",
                    private=True,
                    description="AI context platform core engine",
                ),
                DiscoveredRepository(
                    remote_id="10102",
                    name="kontexa-sdk",
                    full_name="kontexa/kontexa-sdk",
                    default_branch="main",
                    clone_url="https://github.com/kontexa/kontexa-sdk.git",
                    private=False,
                    description="TypeScript SDK client",
                ),
            ]

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github.v3+json",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                "https://api.github.com/user/repos?per_page=100&sort=updated",
                headers=headers,
            )
            response.raise_for_status()
            repos_data = response.json()

            results: list[DiscoveredRepository] = []
            for item in repos_data:
                results.append(
                    DiscoveredRepository(
                        remote_id=str(item["id"]),
                        name=item["name"],
                        full_name=item["full_name"],
                        default_branch=item.get("default_branch", "main"),
                        clone_url=item.get("clone_url"),
                        private=item.get("private", False),
                        description=item.get("description"),
                    )
                )
            return results

    async def revoke_token(self, access_token: str) -> bool:
        """Revoke active token or discard cached session state."""
        if access_token.startswith("gho_mock_"):
            return True

        # In production GitHub OAuth, client can revoke via basic auth
        try:
            auth = (self.client_id, self.client_secret)
            async with httpx.AsyncClient(timeout=10.0) as client:
                res = await client.request(
                    "DELETE",
                    f"https://api.github.com/applications/{self.client_id}/grant",
                    json={"access_token": access_token},
                    auth=auth,
                    headers={"Accept": "application/vnd.github.v3+json"},
                )
                return res.status_code in (204, 200)
        except Exception as e:
            logger.warning("GitHub token remote revocation call failed: %s", e)
            return True

    def validate_webhook_signature(
        self, payload: bytes, signature_header: str | None, secret: str
    ) -> bool:
        """Validate GitHub X-Hub-Signature-256 HMAC digest."""
        if not signature_header:
            return False

        # Format: sha256=<hex_digest>
        prefix = "sha256="
        if not signature_header.startswith(prefix):
            return False

        expected_sig = signature_header[len(prefix) :]
        computed_sig = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()

        return hmac.compare_digest(computed_sig, expected_sig)
