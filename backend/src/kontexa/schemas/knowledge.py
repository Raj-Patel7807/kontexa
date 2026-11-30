"""Pydantic schemas for knowledge documents, versions, chunks, and ingestion status."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DocumentCreateRequest(BaseModel):
    """Payload to initiate document creation via text upload."""

    title: str = Field(min_length=1, max_length=255, description="Document title or display name")
    content: str = Field(min_length=1, description="Raw text or Markdown document content")
    filename: str | None = Field(default=None, description="Optional original filename")
    mime_type: str = Field(default="text/markdown", description="MIME content type")
    metadata: dict[str, Any] | None = Field(default=None, description="Custom document metadata")


class DocumentChunkResponse(BaseModel):
    """Schema representing an individual document chunk."""

    id: uuid.UUID
    document_version_id: uuid.UUID
    chunk_index: int
    content: str
    token_count_approx: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentVersionResponse(BaseModel):
    """Schema representing an immutable document version snapshot."""

    id: uuid.UUID
    document_id: uuid.UUID
    version_number: int
    content_hash: str
    content_length: int
    created_at: datetime
    chunks_count: int = 0

    model_config = {"from_attributes": True}


class DocumentResponse(BaseModel):
    """Schema representing a top-level knowledge document."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    title: str | None
    source_type: str = "upload"
    filename: str | None = None
    mime_type: str | None = None
    content_hash: str | None = None
    latest_version: int = 1
    total_chunks: int = 0
    sync_status: str = "completed"
    metadata: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class IngestionJobResponse(BaseModel):
    """Schema representing the status of a document ingestion job."""

    job_id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None
    document_id: uuid.UUID | None
    status: str
    is_duplicate: bool = False
    chunks_indexed: int = 0
    message: str
    created_at: datetime
