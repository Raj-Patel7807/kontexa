"""Tests for Sprint 13 — Knowledge ingestion pipeline, chunker, validation, and deduplication."""

import tempfile
import uuid
from datetime import UTC, datetime

import pytest

from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models.documents import Document, DocumentChunk, DocumentVersion
from kontexa.database.models.projects import Project
from kontexa.database.models.sync_jobs import SyncJob
from kontexa.database.models.workspaces import Workspace, WorkspaceMember
from kontexa.knowledge.chunker import SlidingWindowChunker
from kontexa.knowledge.exceptions import FileValidationError, MalwareScanRejectedError
from kontexa.knowledge.extractors import extract_text_from_bytes, normalize_text_content
from kontexa.knowledge.storage import LocalStorageAdapter
from kontexa.knowledge.validators import (
    compute_sha256,
    scan_for_malware_signatures,
    validate_file_upload,
)
from kontexa.services.knowledge import KnowledgeService
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

# ---------------------------------------------------------------------------
# Chunker & Text Extraction Unit Tests
# ---------------------------------------------------------------------------


def test_sliding_window_chunker_basic() -> None:
    """Verify sliding window chunker splits long text with proper overlap."""
    chunker = SlidingWindowChunker(target_tokens=50, overlap_tokens=10, chars_per_token=4.0)
    sample_text = (
        "Paragraph 1 explains the architectural philosophy of the modular monolith in detail.\n\n"
        "Paragraph 2 discusses database persistence, foreign key cascading, and tenancy rules.\n\n"
        "Paragraph 3 covers background worker processes, Redis task queues, and job states.\n\n"
        "Paragraph 4 explains AI provider gateways, streaming contracts, and token accounting."
    )
    chunks = chunker.chunk_text(sample_text)

    assert len(chunks) >= 2
    assert chunks[0].chunk_index == 0
    assert chunks[1].chunk_index == 1
    assert len(chunks[0].content) > 0
    assert chunks[0].start_char == 0


def test_text_normalization() -> None:
    """Verify text normalization strips nulls and standardizes line endings."""
    raw = "Hello\x00World\r\n\r\n\r\n\r\nEnd of doc"
    normalized = normalize_text_content(raw)
    assert "\x00" not in normalized
    assert "\r" not in normalized
    assert "Hello" in normalized
    assert "End of doc" in normalized


def test_extract_text_markdown_and_code() -> None:
    """Verify text extraction handles markdown and source code files."""
    md_bytes = b"# Architecture\n\nThis is a system design overview."
    result = extract_text_from_bytes("design.md", md_bytes)
    assert "Architecture" in result
    assert "overview" in result

    py_bytes = b"def calculate_total(a, b):\n    return a + b\n"
    py_result = extract_text_from_bytes("math.py", py_bytes)
    assert "calculate_total" in py_result


def test_extract_text_pdf_header_validation() -> None:
    """Verify non-PDF file claiming .pdf extension fails extraction."""
    invalid_pdf = b"This is plain text not a real pdf"
    with pytest.raises(Exception) as exc_info:
        extract_text_from_bytes("doc.pdf", invalid_pdf)
    assert "valid PDF header" in str(exc_info.value)


# ---------------------------------------------------------------------------
# Validation & Malware Scanning Unit Tests
# ---------------------------------------------------------------------------


def test_file_validation_empty_fails() -> None:
    """Empty files must fail validation."""
    with pytest.raises(FileValidationError) as exc:
        validate_file_upload("empty.txt", b"")
    assert "empty" in str(exc.value)


def test_file_validation_oversized_fails() -> None:
    """Files exceeding size limit must fail validation."""
    oversized = b"A" * 1000
    with pytest.raises(FileValidationError) as exc:
        validate_file_upload("large.txt", oversized, max_bytes=500)
    assert "exceeds maximum allowed limit" in str(exc.value)


def test_file_validation_unsupported_extension_fails() -> None:
    """Files with disallowed extensions (.exe, .sh, .bat) must fail validation."""
    with pytest.raises(FileValidationError) as exc:
        validate_file_upload("script.sh", b"#!/bin/bash\necho hello")
    assert "Unsupported file extension '.sh'" in str(exc.value)


def test_malware_scan_blocks_executable_magic_signatures() -> None:
    """Executable headers (MZ, ELF, Mach-O) must be caught by malware scan."""
    pe_binary = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00"
    with pytest.raises(MalwareScanRejectedError) as exc:
        validate_file_upload("disguised.txt", pe_binary)
    assert "executable binary format" in str(exc.value)

    elf_binary = b"\x7fELF\x02\x01\x01\x00"
    with pytest.raises(MalwareScanRejectedError):
        scan_for_malware_signatures(elf_binary, "fake.md")


def test_content_hashing_sha256() -> None:
    """Content hashing produces predictable SHA-256 digests."""
    data = b"Kontexa AI Knowledge Engine"
    digest = compute_sha256(data)
    assert len(digest) == 64
    assert digest == compute_sha256(data)


# ---------------------------------------------------------------------------
# Knowledge Service End-to-End Pipeline Tests
# ---------------------------------------------------------------------------


class MockKnowledgeSession:
    """In-memory session mock for testing knowledge service lifecycle."""

    def __init__(self) -> None:
        self.workspaces: dict[uuid.UUID, Workspace] = {}
        self.workspace_members: list[WorkspaceMember] = []
        self.projects: dict[uuid.UUID, Project] = {}
        self.documents: dict[uuid.UUID, Document] = {}
        self.document_versions: dict[uuid.UUID, DocumentVersion] = {}
        self.document_chunks: dict[uuid.UUID, DocumentChunk] = {}
        self.sync_jobs: dict[uuid.UUID, SyncJob] = {}

    def add(self, instance: object) -> None:
        now = datetime.now(UTC)
        if isinstance(instance, Workspace):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.workspaces[instance.id] = instance
        elif isinstance(instance, Project):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.projects[instance.id] = instance
        elif isinstance(instance, Document):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            self.documents[instance.id] = instance
        elif isinstance(instance, DocumentVersion):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            self.document_versions[instance.id] = instance
        elif isinstance(instance, DocumentChunk):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            self.document_chunks[instance.id] = instance
        elif isinstance(instance, SyncJob):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            self.sync_jobs[instance.id] = instance

    async def flush(self) -> None:
        pass

    async def commit(self) -> None:
        pass

    async def refresh(self, instance: object) -> None:
        pass

    async def delete(self, instance: object) -> None:
        if isinstance(instance, Document) and instance.id in self.documents:
            del self.documents[instance.id]

    async def execute(self, stmt: object) -> object:
        compiled = stmt.compile()  # type: ignore[attr-defined]
        stmt_str = str(compiled)
        params = compiled.params

        class Result:
            def __init__(self, data: list[object]) -> None:
                self._data = data

            def scalars(self) -> object:
                return self

            def all(self) -> list[object]:
                return self._data

            def scalar_one_or_none(self) -> object | None:
                return self._data[0] if self._data else None

        if "FROM workspaces" in stmt_str:
            ws_id = params.get("id_1") or params.get("id")
            for ws in self.workspaces.values():
                if str(ws.id) == str(ws_id):
                    return Result([ws])
            return Result([])

        if "FROM projects" in stmt_str:
            p_id = params.get("id_1") or params.get("id")
            for p in self.projects.values():
                if str(p.id) == str(p_id):
                    return Result([p])
            return Result([])

        if "FROM workspace_members" in stmt_str and "count" in stmt_str.lower():
            return Result([1])

        if "FROM workspace_members" in stmt_str and "workspace_members.role" in stmt_str:
            return Result([WorkspaceRole.ADMIN])

        if "FROM documents" in stmt_str:
            doc_id = params.get("id_1") or params.get("id")
            if doc_id:
                for d in self.documents.values():
                    if str(d.id) == str(doc_id):
                        return Result([d])
                return Result([])
            return Result(list(self.documents.values()))

        if "FROM document_versions" in stmt_str:
            return Result(list(self.document_versions.values()))

        if "FROM document_chunks" in stmt_str:
            return Result(list(self.document_chunks.values()))

        return Result([])


@pytest.mark.asyncio
async def test_knowledge_service_ingest_and_deduplication() -> None:
    """Verify document upload creates versions, chunks, and deduplicates on identical hash."""
    with tempfile.TemporaryDirectory() as temp_dir:
        storage = LocalStorageAdapter(base_dir=temp_dir)
        session = MockKnowledgeSession()

        ws_id = uuid.uuid4()
        project_id = uuid.uuid4()
        user_id = uuid.uuid4()

        session.add(Workspace(id=ws_id, name="Test WS"))
        session.add(Project(id=project_id, workspace_id=ws_id, name="Test Project"))

        ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
        service = KnowledgeService(
            db=session,  # type: ignore[arg-type]
            ws_service=ws_service,
            storage=storage,
        )

        sample_content = (
            b"# System Architecture\n\n"
            b"Kontexa implements a modular monolith with PostgreSQL and pgvector.\n\n"
            b"Long-running jobs execute in background worker processes."
        )

        # 1. First upload
        doc1, job1 = await service.ingest_file(
            workspace_id=ws_id,
            project_id=project_id,
            user_id=user_id,
            filename="architecture.md",
            content_bytes=sample_content,
            title="Architecture Guide",
        )

        assert doc1.title == "Architecture Guide"
        assert job1.status == "completed"
        assert job1.is_duplicate is False
        assert job1.chunks_indexed >= 1
        assert len(session.documents) == 1
        assert len(session.document_versions) == 1
        assert len(session.document_chunks) >= 1

        # 2. Second upload with identical content — must trigger deduplication
        doc2, job2 = await service.ingest_file(
            workspace_id=ws_id,
            project_id=project_id,
            user_id=user_id,
            filename="architecture_copy.md",
            content_bytes=sample_content,
        )

        assert doc2.id == doc1.id
        assert job2.is_duplicate is True
        # Document and chunk count should remain unchanged (no duplicate records)
        assert len(session.documents) == 1
        assert len(session.document_versions) == 1


@pytest.mark.asyncio
async def test_knowledge_service_tenancy_isolation() -> None:
    """Verify requests to other workspace documents raise ResourceNotFoundError."""
    with tempfile.TemporaryDirectory() as temp_dir:
        storage = LocalStorageAdapter(base_dir=temp_dir)
        session = MockKnowledgeSession()

        ws_a = uuid.uuid4()
        ws_b = uuid.uuid4()
        project_a = uuid.uuid4()
        user_id = uuid.uuid4()

        session.add(Workspace(id=ws_a, name="WS A"))
        session.add(Workspace(id=ws_b, name="WS B"))
        session.add(Project(id=project_a, workspace_id=ws_a, name="Project A"))

        ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
        service = KnowledgeService(
            db=session,  # type: ignore[arg-type]
            ws_service=ws_service,
            storage=storage,
        )

        # Querying with wrong workspace ID must fail
        with pytest.raises(ResourceNotFoundError):
            await service.get_document(
                workspace_id=ws_b,
                project_id=project_a,
                document_id=uuid.uuid4(),
                user_id=user_id,
            )


def test_knowledge_errors_are_client_errors() -> None:
    """Rejected uploads must map to 422, not to an internal server error."""
    from kontexa.knowledge.exceptions import (
        ExtractionError,
        FileValidationError,
        MalwareScanRejectedError,
    )

    for exc in (FileValidationError("x"), MalwareScanRejectedError("x"), ExtractionError("x")):
        assert exc.status_code == 422
    assert FileValidationError("x").code == "FILE_VALIDATION_ERROR"
