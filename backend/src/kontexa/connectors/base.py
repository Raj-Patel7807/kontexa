"""Base interfaces, registries, and capability declarations for external service connectors."""

import abc
import enum
import logging
from dataclasses import dataclass, field

from kontexa.connectors.models import CommitMetadata, FetchedBlobContent, RepoTreeEntry

logger = logging.getLogger(__name__)


class ConnectorType(enum.StrEnum):
    """Supported external service connector provider types."""

    GITHUB = "github"
    SLACK = "slack"
    JIRA = "jira"
    LINEAR = "linear"


class ConnectorCapability(enum.StrEnum):
    """Granular operational capabilities declared by connector adapters."""

    READ_REPOSITORIES = "read:repositories"
    READ_CODE = "read:code"
    READ_ISSUES = "read:issues"
    READ_PULL_REQUESTS = "read:pull_requests"
    WRITE_PULL_REQUESTS = "write:pull_requests"
    WEBHOOKS = "webhooks"


@dataclass
class OAuthAuthorizationUrl:
    """OAuth initiation state and target redirection URL."""

    authorization_url: str
    state: str
    scopes: list[str]


@dataclass
class OAuthTokenBundle:
    """Token response from an OAuth token exchange."""

    access_token: str
    token_type: str = "Bearer"
    refresh_token: str | None = None
    expires_in_seconds: int | None = None
    scopes: list[str] = field(default_factory=list)


@dataclass
class DiscoveredRepository:
    """Repository metadata retrieved from an external provider."""

    remote_id: str
    name: str
    full_name: str
    default_branch: str
    clone_url: str | None
    private: bool = False
    description: str | None = None


class BaseConnector(abc.ABC):
    """Abstract interface defining the lifecycle of an external service connector."""

    @property
    @abc.abstractmethod
    def provider_type(self) -> ConnectorType:
        """Connector provider identifier."""

    @property
    @abc.abstractmethod
    def capabilities(self) -> list[ConnectorCapability]:
        """Declared operational capabilities."""

    @abc.abstractmethod
    def get_authorization_url(
        self, state: str, redirect_uri: str | None = None
    ) -> OAuthAuthorizationUrl:
        """Generate provider-specific OAuth authorization URL with minimal required scopes."""

    @abc.abstractmethod
    async def exchange_code_for_token(
        self, code: str, redirect_uri: str | None = None
    ) -> OAuthTokenBundle:
        """Exchange temporary OAuth code for access token bundle."""

    @abc.abstractmethod
    async def list_repositories(self, access_token: str) -> list[DiscoveredRepository]:
        """List accessible repositories using caller's OAuth token."""

    @abc.abstractmethod
    async def revoke_token(self, access_token: str) -> bool:
        """Revoke active token at provider."""

    @abc.abstractmethod
    async def get_latest_commit(
        self, access_token: str, owner: str, repo: str, branch: str = "main"
    ) -> CommitMetadata:
        """Fetch latest commit metadata on target branch."""

    @abc.abstractmethod
    async def get_repository_tree(
        self, access_token: str, owner: str, repo: str, tree_sha: str
    ) -> list[RepoTreeEntry]:
        """Fetch recursive Git file tree for a given commit or tree SHA."""

    @abc.abstractmethod
    async def get_blob_content(
        self, access_token: str, owner: str, repo: str, file_sha: str, path: str
    ) -> FetchedBlobContent:
        """Fetch raw blob content for a given file SHA."""

    @abc.abstractmethod
    def validate_webhook_signature(
        self, payload: bytes, signature_header: str | None, secret: str
    ) -> bool:
        """Verify HMAC signature of incoming webhook payloads."""


class ConnectorRegistry:
    """Global registry of active connector provider implementations."""

    def __init__(self) -> None:
        self._connectors: dict[ConnectorType, BaseConnector] = {}

    def register(self, connector: BaseConnector) -> None:
        """Register a connector implementation."""
        self._connectors[connector.provider_type] = connector
        logger.info(
            "Registered connector provider '%s' with capabilities %s",
            connector.provider_type.value,
            [c.value for c in connector.capabilities],
        )

    def get(self, provider_type: ConnectorType | str) -> BaseConnector:
        """Retrieve registered connector adapter."""
        key = ConnectorType(provider_type) if isinstance(provider_type, str) else provider_type
        if key not in self._connectors:
            raise ValueError(f"Connector provider '{key.value}' is not registered.")
        return self._connectors[key]

    def list_connectors(self) -> list[BaseConnector]:
        """List all registered connector adapters."""
        return list(self._connectors.values())


# Singleton registry instance
default_registry = ConnectorRegistry()
