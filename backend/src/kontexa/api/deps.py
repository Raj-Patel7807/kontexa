"""Authentication dependencies for FastAPI route handlers."""

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.core.config import Settings
from kontexa.core.exceptions import AuthenticationError, PermissionDeniedError
from kontexa.core.security import verify_csrf_token
from kontexa.database.models import Repository
from kontexa.database.models.sessions import UserSession
from kontexa.database.models.users import User
from kontexa.database.session import get_db
from kontexa.repositories.service import RepositoryService
from kontexa.schemas.workspaces import WorkspaceRole
from kontexa.services.auth import AuthService
from kontexa.services.oauth_login import OAuthLoginService
from kontexa.services.workspaces import WorkspaceService


def get_settings(request: Request) -> Settings:
    """Extract application settings from FastAPI application state or fallback to default."""
    from kontexa.core.config import settings as default_settings

    return getattr(request.app.state, "settings", default_settings)


def get_ai_gateway(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AIGateway:
    """Dependency provider for the singleton AI Gateway orchestrator."""
    gateway: AIGateway | None = getattr(request.app.state, "ai_gateway", None)
    if gateway is None:
        gateway = AIGateway(settings=settings)
        request.app.state.ai_gateway = gateway
    return gateway


def get_auth_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    """Dependency provider for the domain authentication service."""
    return AuthService(db=db, settings=settings)


def get_workspace_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> WorkspaceService:
    """Dependency provider for workspaces and memberships."""
    return WorkspaceService(db=db)


def get_oauth_login_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OAuthLoginService:
    """Dependency provider for signing in with GitHub."""
    return OAuthLoginService(db=db, auth_service=auth_service, settings=settings)


async def get_current_user_and_session(
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> tuple[User, UserSession, str]:
    """Extract and validate the active session cookie, returning user, session, and CSRF token."""
    session_token = request.cookies.get(settings.session_cookie_name)
    if not session_token:
        # Also check Authorization header: Bearer <session_token>
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            session_token = auth_header[7:].strip()

    if not session_token:
        raise AuthenticationError("Authentication required. Please sign in.")

    return await auth_service.validate_session(session_token)


async def get_current_user(
    auth_ctx: Annotated[tuple[User, UserSession, str], Depends(get_current_user_and_session)],
) -> User:
    """Dependency yielding the currently authenticated User model."""
    user, _, _ = auth_ctx
    return user


async def require_csrf(
    request: Request,
    auth_ctx: Annotated[tuple[User, UserSession, str], Depends(get_current_user_and_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Verify CSRF token on mutating requests (POST, PUT, PATCH, DELETE) when using cookie auth."""
    # A bearer token is not sent automatically by browsers, so it needs no CSRF check. The
    # session cookie takes precedence when both are present, so only skip without a cookie.
    auth_header = request.headers.get("Authorization")
    has_cookie = bool(request.cookies.get(settings.session_cookie_name))
    if not has_cookie and auth_header and auth_header.startswith("Bearer "):
        return

    # Check incoming X-CSRF-Token or X-XSRF-Token header
    csrf_token = request.headers.get("x-csrf-token") or request.headers.get("x-xsrf-token")
    if not csrf_token:
        raise PermissionDeniedError("Missing required X-CSRF-Token header.")

    _, session, _ = auth_ctx
    if not verify_csrf_token(str(session.id), csrf_token, settings.csrf_secret):
        raise PermissionDeniedError("Invalid CSRF token.")


@dataclass
class WorkspaceContext:
    """An authorized request inside a workspace."""

    db: AsyncSession
    settings: Settings
    user: User
    workspace_id: uuid.UUID
    role: str


@dataclass
class RepositoryContext(WorkspaceContext):
    """An authorized request for one repository of the workspace."""

    repository: Repository


def workspace_access(
    role: str,
) -> Callable[..., Coroutine[Any, Any, WorkspaceContext]]:
    """Dependency factory: the user must have at least `role` in the workspace of the path."""

    async def dependency(
        workspace_id: uuid.UUID,
        user: Annotated[User, Depends(get_current_user)],
        workspaces: Annotated[WorkspaceService, Depends(get_workspace_service)],
        db: Annotated[AsyncSession, Depends(get_db)],
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> WorkspaceContext:
        actual = await workspaces.require_workspace_access(workspace_id, user.id, role)
        return WorkspaceContext(db, settings, user, workspace_id, actual)

    return dependency


def repository_access(
    role: str,
) -> Callable[..., Coroutine[Any, Any, RepositoryContext]]:
    """Dependency factory: like `workspace_access`, and loads the repository of the path."""

    async def dependency(
        repository_id: uuid.UUID,
        ctx: Annotated[WorkspaceContext, Depends(workspace_access(role))],
    ) -> RepositoryContext:
        service = RepositoryService(ctx.db, ctx.settings)
        repository = await service.get(ctx.workspace_id, repository_id)
        return RepositoryContext(**vars(ctx), repository=repository)

    return dependency


WorkspaceViewer = Annotated[WorkspaceContext, Depends(workspace_access(WorkspaceRole.VIEWER))]
WorkspaceMember = Annotated[WorkspaceContext, Depends(workspace_access(WorkspaceRole.MEMBER))]
WorkspaceAdmin = Annotated[WorkspaceContext, Depends(workspace_access(WorkspaceRole.ADMIN))]
RepositoryViewer = Annotated[RepositoryContext, Depends(repository_access(WorkspaceRole.VIEWER))]
RepositoryMember = Annotated[RepositoryContext, Depends(repository_access(WorkspaceRole.MEMBER))]
RepositoryAdmin = Annotated[RepositoryContext, Depends(repository_access(WorkspaceRole.ADMIN))]
Gateway = Annotated[AIGateway, Depends(get_ai_gateway)]
Csrf = Depends(require_csrf)
