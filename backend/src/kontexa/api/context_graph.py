"""FastAPI route handlers for normalized cross-tool context graph and multi-source queries."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status

from kontexa.api.deps import (
    get_context_graph_service,
    get_current_user,
    require_csrf,
)
from kontexa.database.models.users import User
from kontexa.schemas.context_graph import (
    ContextNodeResponse,
    ContextNodeWithRelationsResponse,
    CrossSourceQueryRequest,
    CrossSourceQueryResponse,
)
from kontexa.services.context_graph import ContextGraphService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/context-graph",
    tags=["Context Graph & Multi-Source Intelligence"],
)


@router.get(
    "/nodes",
    response_model=list[ContextNodeResponse],
    summary="List normalized context nodes",
    description="Retrieve normalized cross-tool nodes in workspace with optional filters.",
)
async def list_context_nodes(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    user: Annotated[User, Depends(get_current_user)],
    graph_service: Annotated[ContextGraphService, Depends(get_context_graph_service)],
    project_id: Annotated[uuid.UUID | None, Query()] = None,
    node_type: Annotated[str | None, Query()] = None,
    provider: Annotated[str | None, Query()] = None,
) -> list[ContextNodeResponse]:
    """List normalized context graph nodes in workspace."""
    return await graph_service.list_workspace_nodes(
        workspace_id=workspace_id,
        user=user,
        project_id=project_id,
        node_type=node_type,
        provider=provider,
    )


@router.get(
    "/nodes/{node_id}",
    response_model=ContextNodeWithRelationsResponse,
    summary="Get context node with explainable relations",
    description="Inspect node details alongside all incoming and outgoing semantic relations.",
)
async def get_context_node_detail(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    node_id: Annotated[uuid.UUID, Path(description="Target context node identifier")],
    user: Annotated[User, Depends(get_current_user)],
    graph_service: Annotated[ContextGraphService, Depends(get_context_graph_service)],
) -> ContextNodeWithRelationsResponse:
    """Fetch node enriched with explainable semantic graph relations."""
    return await graph_service.get_node_with_relations(
        workspace_id=workspace_id,
        node_id=node_id,
        user=user,
    )


@router.post(
    "/sync-linear-github",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Sync and correlate Linear with GitHub",
    description=(
        "Trigger synchronization of Linear issues and establish correlations with GitHub PRs."
    ),
)
async def sync_linear_and_github(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Query(description="Target project identifier")],
    user: Annotated[User, Depends(get_current_user)],
    graph_service: Annotated[ContextGraphService, Depends(get_context_graph_service)],
) -> dict[str, str | int]:
    """Ingest Linear issues and correlate with GitHub pull requests and repositories."""
    return await graph_service.sync_cross_source_linear_and_github(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
    )


@router.post(
    "/query",
    response_model=CrossSourceQueryResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Execute cross-source contextual query",
    description="Query cross-tool graph citing both GitHub and Linear sources with access checks.",
)
async def execute_cross_source_query(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    payload: CrossSourceQueryRequest,
    user: Annotated[User, Depends(get_current_user)],
    graph_service: Annotated[ContextGraphService, Depends(get_context_graph_service)],
) -> CrossSourceQueryResponse:
    """Execute cross-source inquiry returning correlated citations and graph relationships."""
    return await graph_service.execute_cross_source_query(
        workspace_id=workspace_id,
        user=user,
        request=payload,
    )
