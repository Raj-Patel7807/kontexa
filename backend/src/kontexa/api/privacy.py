"""FastAPI route handlers for workspace data export and deletion policy."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, status

from kontexa.api.deps import get_current_user, get_privacy_service, require_csrf
from kontexa.database.models.users import User
from kontexa.services.privacy import PrivacyService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/privacy",
    tags=["Privacy & Data Governance"],
)


@router.get(
    "/export",
    status_code=status.HTTP_200_OK,
    summary="Export workspace data",
    description="Export workspace metadata, projects, repositories, and audit logs (ADMIN+).",
)
async def export_workspace_data(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    user: Annotated[User, Depends(get_current_user)],
    privacy_service: Annotated[PrivacyService, Depends(get_privacy_service)],
) -> dict[str, Any]:
    """Export tenant-scoped workspace data without exposing secrets."""
    return await privacy_service.export_workspace_data(workspace_id=workspace_id, user=user)


@router.delete(
    "/purge",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_csrf)],
    summary="Purge workspace data",
    description=(
        "Soft-delete workspace, projects, repositories, and wipe integration tokens (OWNER)."
    ),
)
async def purge_workspace_data(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    user: Annotated[User, Depends(get_current_user)],
    privacy_service: Annotated[PrivacyService, Depends(get_privacy_service)],
) -> dict[str, str]:
    """Execute workspace deletion and credential wipe policy."""
    return await privacy_service.purge_workspace_data(workspace_id=workspace_id, user=user)
