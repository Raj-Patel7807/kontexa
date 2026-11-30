"""Pydantic schemas for external service connectors, OAuth flows, and repository linking."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from kontexa.connectors.base import ConnectorCapability, ConnectorType


class ConnectorSummaryResponse(BaseModel):
    """Summary of a supported connector provider and its capabilities."""

    provider: ConnectorType
    name: str
    capabilities: list[ConnectorCapability]
    is_connected: bool
    connection_id: uuid.UUID | None = None
    created_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class OAuthInitResponse(BaseModel):
    """Payload returned to client to redirect user to OAuth provider."""

    authorization_url: str
    state: str
    provider: ConnectorType


class OAuthCallbackRequest(BaseModel):
    """Request body containing authorization code and state returned from OAuth callback."""

    code: str = Field(min_length=1, description="Authorization code from provider")
    state: str = Field(min_length=1, description="Anti-CSRF state token")


class DiscoveredRepoResponse(BaseModel):
    """Discovered remote repository eligible for project association."""

    remote_id: str
    name: str
    full_name: str
    default_branch: str
    clone_url: str | None = None
    private: bool = False
    description: str | None = None
    is_linked: bool = False
    linked_project_id: uuid.UUID | None = None


class LinkRepositoriesRequest(BaseModel):
    """Request to link discovered repositories into a project."""

    project_id: uuid.UUID = Field(description="Target project to associate the repositories with")
    repositories: list[DiscoveredRepoResponse] = Field(
        min_length=1, description="List of repositories to link"
    )


class ConnectedRepositoryResponse(BaseModel):
    """Repository model response within Kontexa."""

    model_config = {"from_attributes": True}

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    integration_id: uuid.UUID | None = None
    remote_id: str
    name: str
    full_name: str
    default_branch: str
    clone_url: str | None = None
    status: str
    last_synced_at: datetime | None = None
    created_at: datetime
