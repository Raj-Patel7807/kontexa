"""FastAPI router endpoints for Sprint 19 Tool Registry, Execution, and Approvals."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query

from kontexa.api.deps import (
    get_current_user,
    get_tool_execution_service,
    require_csrf,
    require_workspace_membership,
)
from kontexa.database.models.users import User
from kontexa.schemas.tools import (
    ApprovalDecisionRequest,
    ApprovalRequestCreate,
    ApprovalResponse,
    ToolExecutionRequest,
    ToolExecutionResponse,
)
from kontexa.services.tools import ToolExecutionService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/tools",
    tags=["Tools & Approvals"],
    dependencies=[Depends(require_workspace_membership())],
)


@router.get(
    "",
    response_model=list[dict[str, Any]],
    summary="List Registered Tools",
    description="Retrieve all registered tools, JSON parameter schemas, risk tiers, and policies.",
)
async def list_tools(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    user: Annotated[User, Depends(get_current_user)],
    tool_service: Annotated[ToolExecutionService, Depends(get_tool_execution_service)],
) -> list[dict[str, Any]]:
    return await tool_service.list_available_tools(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
    )


@router.post(
    "/execute",
    dependencies=[Depends(require_csrf)],
    response_model=ToolExecutionResponse,
    summary="Execute Tool",
    description=(
        "Execute a registered tool. Write actions strictly require prior human "
        "approval and immutable plan hash verification."
    ),
)
async def execute_tool(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: ToolExecutionRequest,
    user: Annotated[User, Depends(get_current_user)],
    tool_service: Annotated[ToolExecutionService, Depends(get_tool_execution_service)],
) -> ToolExecutionResponse:
    return await tool_service.execute_tool(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
        request=request,
    )


@router.post(
    "/approvals",
    dependencies=[Depends(require_csrf)],
    response_model=ApprovalResponse,
    summary="Request Action Approval",
    description="Create a pending human approval bound to an immutable plan hash.",
)
async def request_approval(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: ApprovalRequestCreate,
    user: Annotated[User, Depends(get_current_user)],
    tool_service: Annotated[ToolExecutionService, Depends(get_tool_execution_service)],
) -> ApprovalResponse:
    return await tool_service.request_approval(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
        payload=request,
    )


@router.get(
    "/approvals",
    response_model=list[ApprovalResponse],
    summary="List Approvals",
    description="Retrieve all historical and pending action approvals for a project.",
)
async def list_approvals(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    user: Annotated[User, Depends(get_current_user)],
    tool_service: Annotated[ToolExecutionService, Depends(get_tool_execution_service)],
    status: Annotated[str | None, Query(description="Filter by approval status")] = None,
) -> list[ApprovalResponse]:
    return await tool_service.list_approvals(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
        status_filter=status,
    )


@router.post(
    "/approvals/{approval_id}/decision",
    dependencies=[Depends(require_csrf)],
    response_model=ApprovalResponse,
    summary="Approve or Reject Action",
    description="Approve or reject a pending tool execution approval (requires Admin or Owner).",
)
async def decide_approval(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    approval_id: Annotated[uuid.UUID, Path(description="Approval identifier")],
    request: ApprovalDecisionRequest,
    user: Annotated[User, Depends(get_current_user)],
    tool_service: Annotated[ToolExecutionService, Depends(get_tool_execution_service)],
) -> ApprovalResponse:
    return await tool_service.decide_approval(
        workspace_id=workspace_id,
        project_id=project_id,
        approval_id=approval_id,
        user=user,
        decision_req=request,
    )
