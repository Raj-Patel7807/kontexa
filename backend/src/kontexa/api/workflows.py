"""FastAPI router endpoints for Sprint 18 Developer Intelligence Workflows."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path

from kontexa.api.deps import (
    get_current_user,
    get_developer_workflow_service,
    require_csrf,
    require_workspace_membership,
)
from kontexa.database.models.users import User
from kontexa.schemas.workflows import (
    ExplainArchitectureRequest,
    ExplainCodeRequest,
    InvestigateBugRequest,
    ReviewDiffRequest,
    SuggestTestsRequest,
    WorkflowResultResponse,
)
from kontexa.services.workflows import DeveloperWorkflowService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/workflows",
    tags=["Developer Workflows"],
    dependencies=[Depends(require_workspace_membership())],
)


@router.post(
    "/explain-code",
    dependencies=[Depends(require_csrf)],
    response_model=WorkflowResultResponse,
    summary="Explain Selected Code",
    description="Analyze selected code, identify dependencies, and cite repository context.",
)
async def explain_code(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: ExplainCodeRequest,
    user: Annotated[User, Depends(get_current_user)],
    workflow_service: Annotated[DeveloperWorkflowService, Depends(get_developer_workflow_service)],
) -> WorkflowResultResponse:
    return await workflow_service.explain_code(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=request,
    )


@router.post(
    "/explain-architecture",
    dependencies=[Depends(require_csrf)],
    response_model=WorkflowResultResponse,
    summary="Explain Architecture",
    description="Explain a subsystem or layer, citing component boundaries and patterns.",
)
async def explain_architecture(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: ExplainArchitectureRequest,
    user: Annotated[User, Depends(get_current_user)],
    workflow_service: Annotated[DeveloperWorkflowService, Depends(get_developer_workflow_service)],
) -> WorkflowResultResponse:
    return await workflow_service.explain_architecture(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=request,
    )


@router.post(
    "/investigate-bug",
    dependencies=[Depends(require_csrf)],
    response_model=WorkflowResultResponse,
    summary="Investigate Bug",
    description=(
        "Analyze error traces and observed symptoms against repository context, "
        "isolating verified facts from hypotheses."
    ),
)
async def investigate_bug(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: InvestigateBugRequest,
    user: Annotated[User, Depends(get_current_user)],
    workflow_service: Annotated[DeveloperWorkflowService, Depends(get_developer_workflow_service)],
) -> WorkflowResultResponse:
    return await workflow_service.investigate_bug(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=request,
    )


@router.post(
    "/suggest-tests",
    dependencies=[Depends(require_csrf)],
    response_model=WorkflowResultResponse,
    summary="Suggest Tests",
    description="Recommend unit, integration, and edge-case test strategies.",
)
async def suggest_tests(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: SuggestTestsRequest,
    user: Annotated[User, Depends(get_current_user)],
    workflow_service: Annotated[DeveloperWorkflowService, Depends(get_developer_workflow_service)],
) -> WorkflowResultResponse:
    return await workflow_service.suggest_tests(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=request,
    )


@router.post(
    "/review-diff",
    dependencies=[Depends(require_csrf)],
    response_model=WorkflowResultResponse,
    summary="Review Diff",
    description=(
        "Perform automated code review on a git diff patch, detecting security, "
        "performance, and logic issues."
    ),
)
async def review_diff(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: ReviewDiffRequest,
    user: Annotated[User, Depends(get_current_user)],
    workflow_service: Annotated[DeveloperWorkflowService, Depends(get_developer_workflow_service)],
) -> WorkflowResultResponse:
    return await workflow_service.review_diff(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        request=request,
    )
