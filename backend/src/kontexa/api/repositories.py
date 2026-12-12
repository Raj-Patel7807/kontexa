"""FastAPI routes for repository indexing, sync status, and historical sync jobs."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from kontexa.api.deps import (
    get_current_user,
    get_repository_sync_service,
    require_csrf,
)
from kontexa.database.models.users import User
from kontexa.schemas.connectors import ConnectedRepositoryResponse
from kontexa.schemas.sync import RepositorySyncTriggerRequest, SyncJobResponse
from kontexa.services.sync import RepositorySyncService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/repositories",
    tags=["Repositories & Code Intelligence"],
)


@router.get(
    "",
    response_model=list[ConnectedRepositoryResponse],
    summary="List repositories linked to the project with their sync status",
)
async def list_project_repositories(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    user: Annotated[User, Depends(get_current_user)],
    sync_service: Annotated[RepositorySyncService, Depends(get_repository_sync_service)],
) -> list[ConnectedRepositoryResponse]:
    """Return linked repositories, including status and last successful sync time."""
    repos = await sync_service.list_project_repositories(
        workspace_id=workspace_id, project_id=project_id, user_id=user.id
    )
    return [ConnectedRepositoryResponse.model_validate(r) for r in repos]


@router.post(
    "/{repository_id}/sync",
    response_model=SyncJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_csrf)],
    summary="Queue repository indexing or incremental sync for the worker",
)
async def trigger_repository_sync(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    repository_id: Annotated[uuid.UUID, Path(description="Target repository identifier")],
    payload: RepositorySyncTriggerRequest,
    user: Annotated[User, Depends(get_current_user)],
    sync_service: Annotated[RepositorySyncService, Depends(get_repository_sync_service)],
) -> SyncJobResponse:
    """Queue a sync job; the worker indexes the repository and the job status shows progress."""
    return await sync_service.sync_repository(
        workspace_id=workspace_id,
        project_id=project_id,
        repository_id=repository_id,
        user_id=user.id,
        force_reindex=payload.force_reindex,
        trigger="manual",
    )


@router.get(
    "/{repository_id}/jobs",
    response_model=list[SyncJobResponse],
    summary="List synchronization job history for repository",
)
async def list_repository_sync_jobs(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    repository_id: Annotated[uuid.UUID, Path(description="Target repository identifier")],
    user: Annotated[User, Depends(get_current_user)],
    sync_service: Annotated[RepositorySyncService, Depends(get_repository_sync_service)],
) -> list[SyncJobResponse]:
    """List execution history and error diagnostics for repository sync runs."""
    return await sync_service.list_repository_jobs(
        workspace_id=workspace_id,
        repository_id=repository_id,
        user_id=user.id,
    )
