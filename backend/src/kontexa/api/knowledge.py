"""FastAPI route handlers for knowledge ingestion and document management."""

import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Path,
    Query,
    UploadFile,
    status,
)

from kontexa.api.deps import (
    get_current_user,
    get_knowledge_service,
    require_csrf,
)
from kontexa.database.models.users import User
from kontexa.schemas.knowledge import (
    DocumentChunkResponse,
    DocumentCreateRequest,
    DocumentResponse,
    IngestionJobResponse,
)
from kontexa.services.knowledge import KnowledgeService

router = APIRouter(
    prefix="/workspaces/{workspace_id}/projects/{project_id}/documents",
    tags=["Knowledge & Documents"],
)


@router.get(
    "",
    response_model=list[DocumentResponse],
    summary="List knowledge documents",
)
async def list_documents(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    user: Annotated[User, Depends(get_current_user)],
    knowledge_service: Annotated[KnowledgeService, Depends(get_knowledge_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentResponse]:
    """List all knowledge documents indexed within a project."""
    docs = await knowledge_service.list_documents(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        limit=limit,
        offset=offset,
    )
    return [
        DocumentResponse(
            id=d.id,
            workspace_id=d.workspace_id,
            project_id=d.project_id,
            title=d.title,
            source_type=d.metadata_.get("source_type", "upload") if d.metadata_ else "upload",
            filename=d.metadata_.get("filename") if d.metadata_ else None,
            content_hash=d.metadata_.get("content_hash") if d.metadata_ else None,
            total_chunks=d.metadata_.get("chunks_count", 0) if d.metadata_ else 0,
            metadata=d.metadata_,
            created_at=d.created_at,
        )
        for d in docs
    ]


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document details",
)
async def get_document(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    document_id: Annotated[uuid.UUID, Path(description="Target document identifier")],
    user: Annotated[User, Depends(get_current_user)],
    knowledge_service: Annotated[KnowledgeService, Depends(get_knowledge_service)],
) -> DocumentResponse:
    """Retrieve metadata and status for a specific document."""
    doc = await knowledge_service.get_document(
        workspace_id=workspace_id,
        project_id=project_id,
        document_id=document_id,
        user_id=user.id,
    )
    return DocumentResponse(
        id=doc.id,
        workspace_id=doc.workspace_id,
        project_id=doc.project_id,
        title=doc.title,
        source_type=doc.metadata_.get("source_type", "upload") if doc.metadata_ else "upload",
        filename=doc.metadata_.get("filename") if doc.metadata_ else None,
        content_hash=doc.metadata_.get("content_hash") if doc.metadata_ else None,
        total_chunks=doc.metadata_.get("chunks_count", 0) if doc.metadata_ else 0,
        metadata=doc.metadata_,
        created_at=doc.created_at,
    )


@router.get(
    "/{document_id}/chunks",
    response_model=list[DocumentChunkResponse],
    summary="List document chunks",
)
async def list_document_chunks(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    document_id: Annotated[uuid.UUID, Path(description="Target document identifier")],
    user: Annotated[User, Depends(get_current_user)],
    knowledge_service: Annotated[KnowledgeService, Depends(get_knowledge_service)],
) -> list[DocumentChunkResponse]:
    """Retrieve sliding window text chunks for the latest version of a document."""
    chunks = await knowledge_service.list_document_chunks(
        workspace_id=workspace_id,
        project_id=project_id,
        document_id=document_id,
        user_id=user.id,
    )
    return [
        DocumentChunkResponse(
            id=c.id,
            document_version_id=c.document_version_id,
            chunk_index=c.chunk_index,
            content=c.content,
            token_count_approx=len(c.content.split()),
            created_at=c.created_at,
        )
        for c in chunks
    ]


@router.post(
    "/upload",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
    summary="Upload and ingest a document file",
)
async def upload_document(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    file: Annotated[UploadFile, File(description="Document file (Markdown, TXT, PDF, Code)")],
    user: Annotated[User, Depends(get_current_user)],
    knowledge_service: Annotated[KnowledgeService, Depends(get_knowledge_service)],
    title: Annotated[str | None, Form(description="Optional custom title")] = None,
) -> IngestionJobResponse:
    """Upload a file to the knowledge ingestion pipeline with validation and chunking."""
    content_bytes = await file.read()
    filename = file.filename or "uploaded_document.txt"

    _, job_response = await knowledge_service.ingest_file(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        filename=filename,
        content_bytes=content_bytes,
        title=title,
    )
    return job_response


@router.post(
    "",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
    summary="Create document from raw text or Markdown",
)
async def create_text_document(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    payload: DocumentCreateRequest,
    user: Annotated[User, Depends(get_current_user)],
    knowledge_service: Annotated[KnowledgeService, Depends(get_knowledge_service)],
) -> IngestionJobResponse:
    """Create and index a document directly from raw Markdown or text payload."""
    filename = payload.filename or f"{payload.title.lower().replace(' ', '_')}.md"
    content_bytes = payload.content.encode("utf-8")

    _, job_response = await knowledge_service.ingest_file(
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=user.id,
        filename=filename,
        content_bytes=content_bytes,
        title=payload.title,
        custom_metadata=payload.metadata,
    )
    return job_response


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
    summary="Delete a knowledge document",
)
async def delete_document(
    workspace_id: Annotated[uuid.UUID, Path(description="Target workspace identifier")],
    project_id: Annotated[uuid.UUID, Path(description="Target project identifier")],
    document_id: Annotated[uuid.UUID, Path(description="Target document identifier")],
    user: Annotated[User, Depends(get_current_user)],
    knowledge_service: Annotated[KnowledgeService, Depends(get_knowledge_service)],
) -> None:
    """Delete a document, its versions, and associated chunks from storage and database."""
    await knowledge_service.delete_document(
        workspace_id=workspace_id,
        project_id=project_id,
        document_id=document_id,
        user_id=user.id,
    )
