"""FastAPI router endpoints for Sprint 20 Agent Task Planning and Sandbox Execution."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from kontexa.api.deps import (
    get_agent_task_service,
    get_current_user,
    require_csrf,
    require_workspace_membership,
)
from kontexa.database.models.users import User
from kontexa.schemas.tasks import (
    AgentTaskApproveRequest,
    AgentTaskCreateRequest,
    AgentTaskResponse,
)
from kontexa.services.tasks import AgentTaskExecutionService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/tasks",
    tags=["Agent Tasks & Execution"],
    dependencies=[Depends(require_workspace_membership())],
)


@router.post(
    "/plan",
    dependencies=[Depends(require_csrf)],
    response_model=AgentTaskResponse,
    summary="Plan Development Task",
    description="Formulate a structured step-by-step development plan with immutable plan hash.",
)
async def plan_task(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: AgentTaskCreateRequest,
    user: Annotated[User, Depends(get_current_user)],
    task_service: Annotated[AgentTaskExecutionService, Depends(get_agent_task_service)],
) -> AgentTaskResponse:
    return await task_service.plan_task(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
        request=request,
    )


@router.post(
    "/{task_id}/approve",
    dependencies=[Depends(require_csrf)],
    response_model=AgentTaskResponse,
    summary="Approve and Execute Task",
    description="Approve plan hash and dispatch execution inside isolated sandbox.",
)
async def approve_and_execute_task(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    task_id: Annotated[uuid.UUID, Path(description="Task identifier")],
    request: AgentTaskApproveRequest,
    user: Annotated[User, Depends(get_current_user)],
    task_service: Annotated[AgentTaskExecutionService, Depends(get_agent_task_service)],
) -> AgentTaskResponse:
    return await task_service.approve_and_execute_task(
        workspace_id=workspace_id,
        project_id=project_id,
        task_id=task_id,
        user=user,
        approval_req=request,
    )


@router.get(
    "/{task_id}",
    response_model=AgentTaskResponse,
    summary="Get Task Status",
    description="Fetch current execution status, test outcomes, and generated patches.",
)
async def get_task(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    task_id: Annotated[uuid.UUID, Path(description="Task identifier")],
    user: Annotated[User, Depends(get_current_user)],
    task_service: Annotated[AgentTaskExecutionService, Depends(get_agent_task_service)],
) -> AgentTaskResponse:
    return await task_service.get_task(
        workspace_id=workspace_id,
        project_id=project_id,
        task_id=task_id,
        user=user,
    )


@router.get(
    "",
    response_model=list[AgentTaskResponse],
    summary="List Project Tasks",
    description="List all historical and active development tasks for a project.",
)
async def list_tasks(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    user: Annotated[User, Depends(get_current_user)],
    task_service: Annotated[AgentTaskExecutionService, Depends(get_agent_task_service)],
) -> list[AgentTaskResponse]:
    return await task_service.list_tasks(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
    )
