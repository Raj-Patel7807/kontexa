"""FastAPI router endpoints for Sprint 21 GitHub Branch and Draft Pull Request Workflow."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from kontexa.api.deps import (
    get_current_user,
    get_github_pr_service,
    require_csrf,
    require_workspace_membership,
)
from kontexa.database.models.users import User
from kontexa.schemas.pull_requests import (
    CreateDraftPRRequest,
    DraftPRResponse,
    DraftPRReviewSummary,
)
from kontexa.services.pull_requests import GitHubPullRequestService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/pull-requests",
    tags=["GitHub Pull Requests"],
    dependencies=[Depends(require_workspace_membership())],
)


@router.get(
    "/review-summary",
    response_model=DraftPRReviewSummary,
    summary="Review Pre-Flight Draft PR Bundle",
    description=(
        "Inspect changed files, unified diff, test verification status, "
        "and proposed branch prior to draft PR creation."
    ),
)
async def get_pr_review_summary(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    task_id: Annotated[uuid.UUID, Query(description="Completed task identifier")],
    repository_id: Annotated[uuid.UUID, Query(description="Target repository identifier")],
    user: Annotated[User, Depends(get_current_user)],
    pr_service: Annotated[GitHubPullRequestService, Depends(get_github_pr_service)],
) -> DraftPRReviewSummary:
    return await pr_service.get_pr_review_summary(
        workspace_id=workspace_id,
        project_id=project_id,
        task_id=task_id,
        repository_id=repository_id,
        user=user,
    )


@router.post(
    "/create-draft",
    dependencies=[Depends(require_csrf)],
    response_model=DraftPRResponse,
    summary="Create Draft Pull Request",
    description=(
        "Approved write action: pushes branch and creates draft PR on "
        "GitHub bound to verified plan hash."
    ),
)
async def create_draft_pull_request(
    workspace_id: Annotated[uuid.UUID, Path(description="Workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Project identifier")],
    request: CreateDraftPRRequest,
    user: Annotated[User, Depends(get_current_user)],
    pr_service: Annotated[GitHubPullRequestService, Depends(get_github_pr_service)],
) -> DraftPRResponse:
    return await pr_service.create_draft_pull_request(
        workspace_id=workspace_id,
        project_id=project_id,
        user=user,
        request=request,
    )
