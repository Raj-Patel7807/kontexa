"""Knowledge domain service for ingesting, versioning, chunking, and managing documents."""

import logging
import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import EmbeddingRequest
from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models.documents import Document, DocumentChunk, DocumentVersion
from kontexa.database.models.sync_jobs import SyncJob
from kontexa.knowledge.chunker import SlidingWindowChunker, TextChunk
from kontexa.knowledge.extractors import extract_text_from_bytes
from kontexa.knowledge.storage import BaseStorageAdapter, LocalStorageAdapter
from kontexa.knowledge.validators import compute_sha256, validate_file_upload
from kontexa.schemas.knowledge import IngestionJobResponse
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)


class KnowledgeService:
    """Service orchestrating knowledge document ingestion, chunking, and deduplication."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        storage: BaseStorageAdapter | None = None,
        chunker: SlidingWindowChunker | None = None,
        ai_gateway: AIGateway | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.storage = storage or LocalStorageAdapter()
        self.chunker = chunker or SlidingWindowChunker()
        self.ai_gateway = ai_gateway or AIGateway()

    async def list_documents(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Document]:
        """List documents scoped to a project with workspace verification."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )

        query = (
            select(Document)
            .where(
                Document.workspace_id == workspace_id,
                Document.project_id == project_id,
            )
            .order_by(desc(Document.created_at))
            .limit(limit)
            .offset(offset)
        )
        res = await self.db.execute(query)
        return list(res.scalars().all())

    async def get_document(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Document:
        """Fetch a specific document asserting tenancy boundaries."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )

        query = select(Document).where(
            Document.id == document_id,
            Document.workspace_id == workspace_id,
            Document.project_id == project_id,
        )
        res = await self.db.execute(query)
        doc = res.scalar_one_or_none()
        if not doc:
            raise ResourceNotFoundError(f"Document {document_id} not found in this project.")
        return doc

    async def list_document_chunks(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[DocumentChunk]:
        """Retrieve chunks belonging to the latest version of a document."""
        # Assert tenancy
        await self.get_document(workspace_id, project_id, document_id, user_id)

        # Find latest version
        v_query = (
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(desc(DocumentVersion.created_at))
            .limit(1)
        )
        v_res = await self.db.execute(v_query)
        version = v_res.scalar_one_or_none()
        if not version:
            return []

        c_query = (
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version.id)
            .order_by(DocumentChunk.chunk_index.asc())
        )
        c_res = await self.db.execute(c_query)
        return list(c_res.scalars().all())

    async def ingest_file(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        filename: str,
        content_bytes: bytes,
        title: str | None = None,
        custom_metadata: dict[str, Any] | None = None,
    ) -> tuple[Document, IngestionJobResponse]:
        """Execute full upload-to-index lifecycle for an uploaded document.

        1. Authorize workspace membership (minimum MEMBER role).
        2. Validate file size, extension, and scan for malware magic bytes.
        3. Extract normalized text content (supporting MD, TXT, code, PDF).
        4. Compute SHA-256 content hash for deduplication.
        5. Check for existing version with identical hash in this project.
           - If duplicate: reuse existing version, avoid duplicate chunking.
        6. Persist raw blob to storage adapter.
        7. Chunk text using sliding-window chunker (500 tokens / 50 overlap).
        8. Persist Document, DocumentVersion, and DocumentChunk records.
        9. Record observable SyncJob execution status.

        Args:
            workspace_id: ID of the owning workspace.
            project_id: ID of the owning project.
            user_id: ID of the authenticated user performing the upload.
            filename: Original file name with extension.
            content_bytes: Raw binary payload.
            title: Optional custom document title (defaults to filename).
            custom_metadata: Optional arbitrary metadata dictionary.

        Returns:
            tuple[Document, IngestionJobResponse]: Created or matched Document and job audit status.
        """
        # 1. Authorize workspace membership
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        # Verify project belongs to workspace
        await self.ws_service.get_project(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
        )

        # 2. File validation & malware scanning
        validate_file_upload(filename=filename, content=content_bytes)

        # 3. Content extraction and normalization
        normalized_text = extract_text_from_bytes(filename=filename, content=content_bytes)

        # 4. Content hashing for deduplication
        content_hash = compute_sha256(content_bytes)
        doc_title = title or filename

        # 5. Deduplication check: check if a document with this hash already exists in this project
        doc_query = select(Document).where(
            Document.workspace_id == workspace_id,
            Document.project_id == project_id,
        )
        existing_docs = (await self.db.execute(doc_query)).scalars().all()
        for doc in existing_docs:
            if doc.metadata_ and doc.metadata_.get("content_hash") == content_hash:
                logger.info(
                    "Deduplication hit for hash %s in project %s (doc_id=%s)",
                    content_hash,
                    project_id,
                    doc.id,
                )
                # Count existing chunks
                v_query = (
                    select(DocumentVersion)
                    .where(DocumentVersion.document_id == doc.id)
                    .order_by(desc(DocumentVersion.created_at))
                    .limit(1)
                )
                v_res = await self.db.execute(v_query)
                latest_v = v_res.scalar_one_or_none()
                chunks_count = 0
                if latest_v:
                    chunks_count = len(
                        (
                            await self.db.execute(
                                select(DocumentChunk).where(
                                    DocumentChunk.document_version_id == latest_v.id
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )

                job_record = SyncJob(
                    workspace_id=workspace_id,
                    project_id=project_id,
                    job_type="document_ingestion",
                    status="completed",
                    metadata_={
                        "document_id": str(doc.id),
                        "filename": filename,
                        "is_duplicate": True,
                        "content_hash": content_hash,
                        "chunks_count": chunks_count,
                    },
                )
                self.db.add(job_record)
                await self.db.commit()
                await self.db.refresh(job_record)

                return doc, IngestionJobResponse(
                    job_id=job_record.id,
                    workspace_id=workspace_id,
                    project_id=project_id,
                    document_id=doc.id,
                    status="completed",
                    is_duplicate=True,
                    chunks_indexed=chunks_count,
                    message="Document content identical to existing version; deduplicated.",
                    created_at=job_record.created_at,
                )

        # 6. Save raw file to storage adapter
        storage_path = await self.storage.save_file(
            workspace_id=workspace_id,
            project_id=project_id,
            filename=filename,
            content=content_bytes,
        )

        # 7. Chunk normalized text
        chunks: list[TextChunk] = self.chunker.chunk_text(normalized_text)

        # 8. Generate embeddings for chunks via AI gateway
        chunk_texts = [c.content for c in chunks]
        embeddings: list[list[float]] = []
        if chunk_texts:
            try:
                emb_res = await self.ai_gateway.generate_embeddings(
                    EmbeddingRequest(texts=chunk_texts)
                )
                embeddings = emb_res.embeddings
            except Exception as e:
                logger.warning(
                    "Embedding generation skipped or failed during document ingestion: %s", e
                )

        # 9. Create Document and DocumentVersion records
        metadata_payload = {
            "filename": filename,
            "content_hash": content_hash,
            "storage_path": storage_path,
            "file_size_bytes": len(content_bytes),
            "source_type": "upload",
            "extracted_chars": len(normalized_text),
            "chunks_count": len(chunks),
            "uploaded_by_user_id": str(user_id),
        }
        if custom_metadata:
            metadata_payload.update(custom_metadata)

        document = Document(
            workspace_id=workspace_id,
            project_id=project_id,
            title=doc_title,
            metadata_=metadata_payload,
        )
        self.db.add(document)
        await self.db.flush()

        document_version = DocumentVersion(
            document_id=document.id,
            content=normalized_text,
        )
        self.db.add(document_version)
        await self.db.flush()

        # Insert chunks with generated embeddings
        for i, c in enumerate(chunks):
            chunk_embedding = embeddings[i] if i < len(embeddings) else None
            chunk_record = DocumentChunk(
                document_version_id=document_version.id,
                chunk_index=c.chunk_index,
                content=c.content,
                embedding=chunk_embedding,
            )
            self.db.add(chunk_record)

        # 10. Record SyncJob for observability
        job_record = SyncJob(
            workspace_id=workspace_id,
            project_id=project_id,
            job_type="document_ingestion",
            status="completed",
            metadata_={
                "document_id": str(document.id),
                "filename": filename,
                "is_duplicate": False,
                "content_hash": content_hash,
                "chunks_count": len(chunks),
                "storage_path": storage_path,
            },
        )
        self.db.add(job_record)

        await self.db.commit()
        await self.db.refresh(document)
        await self.db.refresh(job_record)

        return document, IngestionJobResponse(
            job_id=job_record.id,
            workspace_id=workspace_id,
            project_id=project_id,
            document_id=document.id,
            status="completed",
            is_duplicate=False,
            chunks_indexed=len(chunks),
            message=f"Extracted {len(normalized_text)} chars and indexed {len(chunks)} chunks.",
            created_at=job_record.created_at,
        )

    async def delete_document(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Delete a document and associated versions, chunks, and storage blob."""
        doc = await self.get_document(workspace_id, project_id, document_id, user_id)

        # Verify admin/owner role for deletion
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.ADMIN,
        )

        storage_path = doc.metadata_.get("storage_path") if doc.metadata_ else None
        if storage_path:
            try:
                await self.storage.delete_file(storage_path)
            except Exception as exc:
                logger.warning("Could not delete storage file '%s': %s", storage_path, exc)

        await self.db.delete(doc)
        await self.db.commit()
