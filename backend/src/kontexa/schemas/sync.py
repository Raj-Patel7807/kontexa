"""Pydantic schemas for repository synchronization and incremental updates."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RepositorySyncTriggerRequest(BaseModel):
    """Request payload to initiate or re-index a repository."""

    force_reindex: bool = Field(
        default=False,
        description="Whether to purge previous indexed versions and rebuild from scratch",
    )


class SyncJobResponse(BaseModel):
    """Execution status and observability metrics of a synchronization job."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None
    job_type: str
    status: str
    trigger: str
    started_at: datetime | None
    ended_at: datetime | None
    records_processed: int
    error_message: str | None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class RepositoryDetailResponse(BaseModel):
    """Detailed repository model with sync status and commit provenance."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    integration_id: uuid.UUID | None
    remote_id: str
    name: str
    full_name: str
    default_branch: str
    clone_url: str | None
    status: str
    last_synced_at: datetime | None
    index_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
