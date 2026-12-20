"""GitHub connection of a workspace, and the webhook endpoint."""

import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.api.deps import Csrf, WorkspaceAdmin, WorkspaceViewer, get_settings
from kontexa.core.config import Settings
from kontexa.core.exceptions import (
    AuthenticationError,
    ConnectorNotConfiguredError,
    ValidationError,
)
from kontexa.database.session import get_db
from kontexa.github.connection import GitHubConnectionService
from kontexa.github.webhooks import process_delivery, valid_signature

router = APIRouter(prefix="/workspaces/{workspace_id}/github", tags=["GitHub"])
webhook_router = APIRouter(prefix="/webhooks", tags=["GitHub"])


class ConnectionOut(BaseModel):
    """Connection state. `configured` is false while the server has no GitHub OAuth app."""

    configured: bool
    connected: bool
    account: str | None = None
    scopes: list[str] = []
    connected_at: datetime | None = None


class OAuthCallback(BaseModel):
    code: str = Field(min_length=1, max_length=500)
    state: str = Field(min_length=1, max_length=2000)


@router.get("")
async def get_connection(ctx: WorkspaceViewer) -> ConnectionOut:
    """Whether the workspace is connected, and as which account."""
    connection = await GitHubConnectionService(ctx.db, ctx.settings).get(ctx.workspace_id)
    configured = bool(ctx.settings.github_client_id and ctx.settings.github_client_secret)
    if connection is None:
        return ConnectionOut(configured=configured, connected=False)
    return ConnectionOut(
        configured=configured,
        connected=True,
        account=connection.account_login,
        scopes=connection.scopes,
        connected_at=connection.updated_at,
    )


@router.post("/authorize", dependencies=[Csrf])
async def authorize(ctx: WorkspaceAdmin) -> dict[str, str]:
    """URL of GitHub's consent page."""
    service = GitHubConnectionService(ctx.db, ctx.settings)
    return {"url": service.authorization_url(ctx.workspace_id, ctx.user.id)}


@router.post("/callback", dependencies=[Csrf])
async def callback(payload: OAuthCallback, ctx: WorkspaceAdmin) -> ConnectionOut:
    """Finish the OAuth flow."""
    await GitHubConnectionService(ctx.db, ctx.settings).connect(
        ctx.workspace_id, ctx.user.id, payload.code, payload.state
    )
    return await get_connection(ctx)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Csrf])
async def disconnect(ctx: WorkspaceAdmin) -> None:
    """Delete the stored token and revoke it on GitHub."""
    await GitHubConnectionService(ctx.db, ctx.settings).disconnect(ctx.workspace_id, ctx.user.id)


@webhook_router.post("/github", status_code=status.HTTP_202_ACCEPTED)
async def github_webhook(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_github_event: Annotated[str, Header()],
    x_github_delivery: Annotated[str, Header()],
    x_hub_signature_256: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    """Receive push and pull request events signed with the webhook secret."""
    if not settings.github_webhook_secret:
        raise ConnectorNotConfiguredError("GitHub webhook")
    body = await request.body()
    if not valid_signature(body, x_hub_signature_256, settings.github_webhook_secret):
        raise AuthenticationError("Invalid webhook signature.")
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise ValidationError("The payload is not JSON.") from exc
    if not isinstance(payload, dict):
        raise ValidationError("The payload is not an object.")
    result = await process_delivery(db, settings, x_github_delivery, x_github_event, payload)
    return {"result": result}
