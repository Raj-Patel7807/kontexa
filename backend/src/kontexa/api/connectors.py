"""FastAPI route handlers for external service connectors, OAuth web flows, and repo attachment."""

import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request, status

from kontexa.api.deps import (
    get_connector_service,
    get_current_user,
    get_repository_sync_service,
    require_csrf,
)
from kontexa.connectors.base import ConnectorType, default_registry
from kontexa.core.config import settings as default_settings
from kontexa.database.models.users import User
from kontexa.schemas.connectors import (
    ConnectedRepositoryResponse,
    ConnectorSummaryResponse,
    DiscoveredRepoResponse,
    LinkRepositoriesRequest,
    OAuthCallbackRequest,
    OAuthInitResponse,
)
from kontexa.services.connectors import ConnectorService
from kontexa.services.sync import RepositorySyncService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/connectors",
    tags=["Connectors & Integrations"],
)


@router.get(
    "",
    response_model=list[ConnectorSummaryResponse],
    summary="List available connectors and connection status",
)
async def list_workspace_connectors(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    user: Annotated[User, Depends(get_current_user)],
    conn_service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> list[ConnectorSummaryResponse]:
    """Retrieve all supported connector providers and their live connection status."""
    return await conn_service.list_connectors(workspace_id=workspace_id, user_id=user.id)


@router.post(
    "/{provider}/oauth/init",
    response_model=OAuthInitResponse,
    dependencies=[Depends(require_csrf)],
    summary="Initialize OAuth authorization flow",
)
async def initiate_connector_oauth(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    provider: Annotated[ConnectorType, Path(description="Target provider (e.g. github)")],
    user: Annotated[User, Depends(get_current_user)],
    conn_service: Annotated[ConnectorService, Depends(get_connector_service)],
    redirect_uri: Annotated[str | None, Query(description="Custom redirect URI")] = None,
) -> OAuthInitResponse:
    """Generate provider OAuth authorization redirect URL with anti-CSRF state."""
    return await conn_service.initiate_oauth(
        workspace_id=workspace_id,
        user_id=user.id,
        provider=provider,
        redirect_uri=redirect_uri,
    )


@router.post(
    "/{provider}/oauth/callback",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Exchange OAuth authorization code for encrypted tokens",
)
async def complete_connector_oauth(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    provider: Annotated[ConnectorType, Path(description="Target provider")],
    payload: OAuthCallbackRequest,
    user: Annotated[User, Depends(get_current_user)],
    conn_service: Annotated[ConnectorService, Depends(get_connector_service)],
    redirect_uri: Annotated[str | None, Query(description="Matching redirect URI")] = None,
) -> dict[str, str]:
    """Complete OAuth code exchange, encrypt token at rest, and enable workspace integration."""
    await conn_service.handle_oauth_callback(
        workspace_id=workspace_id,
        user_id=user.id,
        provider=provider,
        payload=payload,
        redirect_uri=redirect_uri,
    )
    return {"status": "connected", "provider": provider.value}


@router.delete(
    "/{provider}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
    summary="Disconnect integration and revoke tokens",
)
async def disconnect_connector(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    provider: Annotated[ConnectorType, Path(description="Target provider")],
    user: Annotated[User, Depends(get_current_user)],
    conn_service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> None:
    """Safely revoke tokens at provider and disable the integration."""
    await conn_service.disconnect(
        workspace_id=workspace_id,
        user_id=user.id,
        provider=provider,
    )


@router.get(
    "/{provider}/repositories",
    response_model=list[DiscoveredRepoResponse],
    summary="List remote repositories accessible to connector",
)
async def list_remote_repositories(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    provider: Annotated[ConnectorType, Path(description="Target provider")],
    user: Annotated[User, Depends(get_current_user)],
    conn_service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> list[DiscoveredRepoResponse]:
    """Retrieve list of repositories accessible via active integration credentials."""
    return await conn_service.list_remote_repositories(
        workspace_id=workspace_id,
        user_id=user.id,
        provider=provider,
    )


@router.post(
    "/{provider}/repositories/link",
    response_model=list[ConnectedRepositoryResponse],
    dependencies=[Depends(require_csrf)],
    summary="Attach selected repositories to a project",
)
async def link_project_repositories(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    provider: Annotated[ConnectorType, Path(description="Target provider")],
    payload: LinkRepositoriesRequest,
    user: Annotated[User, Depends(get_current_user)],
    conn_service: Annotated[ConnectorService, Depends(get_connector_service)],
) -> list[ConnectedRepositoryResponse]:
    """Link remote repositories into project for indexing."""
    return await conn_service.link_repositories(
        workspace_id=workspace_id,
        user_id=user.id,
        request=payload,
        provider=provider,
    )


# ---------------------------------------------------------------------------
# Inbound Webhook Endpoint
# ---------------------------------------------------------------------------

webhook_router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"],
)


@webhook_router.post(
    "/github",
    status_code=status.HTTP_200_OK,
    summary="Inbound GitHub webhook receiver",
)
async def receive_github_webhook(
    request: Request,
    sync_service: Annotated[RepositorySyncService, Depends(get_repository_sync_service)],
    x_hub_signature_256: Annotated[str | None, Header()] = None,
    x_github_event: Annotated[str | None, Header()] = None,
) -> dict[str, str | int]:
    """Receive and validate HMAC SHA-256 signed GitHub webhooks."""
    body = await request.body()
    connector = default_registry.get(ConnectorType.GITHUB)
    secret = default_settings.github_webhook_secret or ""

    if not connector.validate_webhook_signature(body, x_hub_signature_256, secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing GitHub webhook signature.",
        )

    queued = 0
    if x_github_event == "push":
        try:
            event = json.loads(body)
            repo_full_name = str(event["repository"]["full_name"])
            ref = str(event["ref"])
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Malformed push payload.") from exc
        queued = await sync_service.enqueue_for_push(repo_full_name, ref)
    return {"status": "accepted", "queued": queued}
