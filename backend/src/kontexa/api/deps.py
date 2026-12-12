"""Authentication dependencies for FastAPI route handlers."""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.core.config import Settings
from kontexa.core.exceptions import AuthenticationError, PermissionDeniedError
from kontexa.core.security import verify_csrf_token
from kontexa.database.models.sessions import UserSession
from kontexa.database.models.users import User
from kontexa.database.session import get_db
from kontexa.schemas.workspaces import WorkspaceRole
from kontexa.services.auth import AuthService
from kontexa.services.code import CodeSearchService
from kontexa.services.connectors import ConnectorService
from kontexa.services.context_graph import ContextGraphService
from kontexa.services.conversations import ConversationService
from kontexa.services.knowledge import KnowledgeService
from kontexa.services.oauth_login import OAuthLoginService
from kontexa.services.privacy import PrivacyService
from kontexa.services.pull_requests import GitHubPullRequestService
from kontexa.services.rag import RAGService
from kontexa.services.sync import RepositorySyncService
from kontexa.services.tasks import AgentTaskExecutionService
from kontexa.services.tools import ToolExecutionService
from kontexa.services.workflows import DeveloperWorkflowService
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
    """Dependency provider for workspace and project tenancy isolation operations."""
    return WorkspaceService(db=db)


def get_conversation_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> ConversationService:
    """Dependency provider for conversation and message persistence operations."""
    return ConversationService(db=db, ws_service=ws_service, ai_gateway=ai_gateway)


def get_knowledge_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> KnowledgeService:
    """Dependency provider for knowledge document ingestion and chunking operations."""
    return KnowledgeService(db=db, ws_service=ws_service, ai_gateway=ai_gateway)


def get_rag_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> RAGService:
    """Dependency provider for grounded answer retrieval and RAG synthesis operations."""
    return RAGService(db=db, ws_service=ws_service, ai_gateway=ai_gateway)


def get_connector_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ConnectorService:
    """Dependency provider for external service connector operations."""
    return ConnectorService(db=db, ws_service=ws_service, settings=settings)


def get_repository_sync_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RepositorySyncService:
    """Dependency provider for repository synchronization and indexing operations."""
    return RepositorySyncService(
        db=db, ws_service=ws_service, ai_gateway=ai_gateway, settings=settings
    )


def get_code_search_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> CodeSearchService:
    """Dependency provider for code intelligence and codebase search operations."""
    return CodeSearchService(db=db, ws_service=ws_service, ai_gateway=ai_gateway)


def get_developer_workflow_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    code_service: Annotated[CodeSearchService, Depends(get_code_search_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> DeveloperWorkflowService:
    """Dependency provider for developer intelligence workflows."""
    return DeveloperWorkflowService(
        db=db,
        ws_service=ws_service,
        code_service=code_service,
        ai_gateway=ai_gateway,
    )


def get_tool_execution_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> ToolExecutionService:
    """Dependency provider for tool execution and approval policies."""
    return ToolExecutionService(db=db, ws_service=ws_service)


def get_agent_task_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    code_service: Annotated[CodeSearchService, Depends(get_code_search_service)],
    tool_service: Annotated[ToolExecutionService, Depends(get_tool_execution_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
) -> AgentTaskExecutionService:
    """Dependency provider for agent development task planning and execution."""
    return AgentTaskExecutionService(
        db=db,
        ws_service=ws_service,
        code_service=code_service,
        tool_service=tool_service,
        ai_gateway=ai_gateway,
    )


def get_github_pr_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    task_service: Annotated[AgentTaskExecutionService, Depends(get_agent_task_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> GitHubPullRequestService:
    """Dependency provider for GitHub draft pull request workflows."""
    return GitHubPullRequestService(
        db=db,
        ws_service=ws_service,
        task_service=task_service,
        settings=settings,
    )


def get_context_graph_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ai_gateway: Annotated[AIGateway, Depends(get_ai_gateway)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ContextGraphService:
    """Dependency provider for normalized cross-tool context graph service."""
    return ContextGraphService(
        db=db,
        ws_service=ws_service,
        ai_gateway=ai_gateway,
        settings=settings,
    )


def get_privacy_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> PrivacyService:
    """Dependency provider for workspace data export and deletion policy service."""
    return PrivacyService(db=db, ws_service=ws_service)


def get_oauth_login_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OAuthLoginService:
    """Dependency provider for Google OIDC and GitHub OAuth user authentication."""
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


def require_workspace_membership(
    min_role: str = WorkspaceRole.VIEWER,
) -> Callable[..., object]:
    """Dependency factory enforcing workspace membership and role authorization."""

    async def _workspace_auth_dependency(
        workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
        user: Annotated[User, Depends(get_current_user)],
        ws_service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    ) -> str:
        return await ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=min_role,
        )

    return _workspace_auth_dependency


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
