"""Unit & integration tests for Sprint 16 — Repository indexing and incremental sync."""

import uuid
from datetime import UTC, datetime

import pytest

from kontexa.ai.gateway import AIGateway
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.connectors.crypto import encrypt_token
from kontexa.connectors.filters import is_path_indexable
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.documents import Document, DocumentChunk, DocumentVersion
from kontexa.database.models.integrations import Integration
from kontexa.database.models.projects import Project
from kontexa.database.models.repositories import Repository
from kontexa.database.models.sync_jobs import SyncJob
from kontexa.database.models.workspaces import Workspace
from kontexa.services.sync import RepositorySyncService
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

# ---------------------------------------------------------------------------
# File Tree Filter Unit Tests
# ---------------------------------------------------------------------------


def test_tree_entry_filter_rules() -> None:
    """Verify repository path filtering handles extensions, directories, and size limits."""
    # Indexable code & documentation
    assert is_path_indexable("src/kontexa/main.py").should_index is True
    assert is_path_indexable("docs/architecture.md").should_index is True
    assert is_path_indexable("Dockerfile").should_index is True

    # Ignored directories
    assert is_path_indexable("node_modules/react/index.js").should_index is False
    assert is_path_indexable(".git/config").should_index is False
    assert is_path_indexable("dist/bundle.js").should_index is False

    # Ignored locks and binaries
    assert is_path_indexable("package-lock.json").should_index is False
    assert is_path_indexable("assets/logo.png").should_index is False
    assert is_path_indexable("bin/app.exe").should_index is False

    # File exceeding size limit
    assert (
        is_path_indexable(
            "large.txt", size_bytes=2 * 1024 * 1024, max_bytes=1024 * 1024
        ).should_index
        is False
    )


# ---------------------------------------------------------------------------
# Repository Sync & Incremental Indexing Tests
# ---------------------------------------------------------------------------


class MockSyncSession:
    """In-memory session mock for testing repository synchronization workflows."""

    def __init__(self) -> None:
        self.workspaces: dict[uuid.UUID, Workspace] = {}
        self.projects: dict[uuid.UUID, Project] = {}
        self.integrations: dict[uuid.UUID, Integration] = {}
        self.repositories: dict[uuid.UUID, Repository] = {}
        self.documents: dict[uuid.UUID, Document] = {}
        self.document_versions: dict[uuid.UUID, DocumentVersion] = {}
        self.document_chunks: dict[uuid.UUID, DocumentChunk] = {}
        self.sync_jobs: dict[uuid.UUID, SyncJob] = {}
        self.audit_logs: list[AuditLog] = []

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
        elif isinstance(instance, Integration):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.integrations[instance.id] = instance
        elif isinstance(instance, Repository):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.repositories[instance.id] = instance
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
        elif isinstance(instance, AuditLog):
            self.audit_logs.append(instance)

    async def flush(self) -> None:
        pass

    async def commit(self) -> None:
        pass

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

        if "FROM workspace_members" in stmt_str:
            return Result([WorkspaceRole.ADMIN])

        if "FROM repositories" in stmt_str:
            r_id = params.get("id_1") or params.get("id")
            if r_id:
                for r in self.repositories.values():
                    if str(r.id) == str(r_id):
                        return Result([r])
                return Result([])
            return Result(list(self.repositories.values()))

        if "FROM integrations" in stmt_str:
            return Result(list(self.integrations.values()))

        if "FROM documents" in stmt_str:
            doc_title = params.get("title_1") or params.get("title")
            if doc_title:
                for d in self.documents.values():
                    if d.title == doc_title:
                        return Result([d])
                return Result([])
            return Result(list(self.documents.values()))

        if "FROM sync_jobs" in stmt_str:
            return Result(list(self.sync_jobs.values()))

        return Result([])


@pytest.mark.asyncio
async def test_repository_indexing_lifecycle_and_provenance() -> None:
    """Verify repository sync indexes files and stores provenance metadata."""
    session = MockSyncSession()
    mock_provider = MockAIProvider()
    ai_gateway = AIGateway(custom_providers={"mock": mock_provider})

    ws_id = uuid.uuid4()
    project_id = uuid.uuid4()
    user_id = uuid.uuid4()
    repo_id = uuid.uuid4()

    session.add(Workspace(id=ws_id, name="Eng WS"))
    session.add(Project(id=project_id, workspace_id=ws_id, name="Core Project"))

    # Add active integration with encrypted token
    integration = Integration(
        workspace_id=ws_id,
        type="github",
        config={
            "encrypted_token": encrypt_token("gho_mock_token_sync_123"),
            "scopes": ["repo"],
        },
        enabled=True,
    )
    session.add(integration)

    repo = Repository(
        id=repo_id,
        workspace_id=ws_id,
        project_id=project_id,
        integration_id=integration.id,
        remote_id="10101",
        name="kontexa-core",
        full_name="kontexa/kontexa-core",
        default_branch="main",
        status="not_indexed",
    )
    session.add(repo)

    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    sync_service = RepositorySyncService(
        db=session,  # type: ignore[arg-type]
        ws_service=ws_service,
        ai_gateway=ai_gateway,
    )

    # 1. Initial Sync: the API only queues the job; a duplicate request reuses it
    queued = await sync_service.sync_repository(
        workspace_id=ws_id,
        project_id=project_id,
        repository_id=repo_id,
        user_id=user_id,
        force_reindex=False,
    )
    assert queued.status == "pending"
    assert repo.status == "queued"
    duplicate = await sync_service.sync_repository(
        workspace_id=ws_id, project_id=project_id, repository_id=repo_id, user_id=user_id
    )
    assert duplicate.id == queued.id
    assert len(session.sync_jobs) == 1

    job_res = await sync_service.run_sync_job(session.sync_jobs[queued.id])
    assert job_res.status == "completed"
    # Mock tree has README.md and src/main.py (package-lock.json is filtered out)
    assert job_res.records_processed == 2
    assert repo.status == "indexed"
    assert repo.last_synced_at is not None
    assert repo.index_metadata["last_commit_sha"] == "a1b2c3d4e5f67890123456789abcdef012345678"

    # Verify document provenance stored in database
    assert len(session.documents) == 2
    assert len(session.document_versions) == 2
    assert len(session.document_chunks) >= 2

    sample_doc = list(session.documents.values())[0]
    assert sample_doc.metadata_["provider"] == "github"
    assert sample_doc.metadata_["repository_id"] == str(repo.id)
    assert sample_doc.metadata_["branch"] == "main"
    assert "blob_sha" in sample_doc.metadata_

    # 2. Incremental Sync (No-op when commit has not changed)
    queued_2 = await sync_service.sync_repository(
        workspace_id=ws_id,
        project_id=project_id,
        repository_id=repo_id,
        user_id=user_id,
        force_reindex=False,
    )
    assert queued_2.id != queued.id
    job_res_2 = await sync_service.run_sync_job(session.sync_jobs[queued_2.id])
    assert job_res_2.status == "completed"
    assert job_res_2.records_processed == 0  # Zero re-indexed records
    # Database document count should not duplicate
    assert len(session.documents) == 2


async def test_push_webhook_queues_each_linked_copy_once() -> None:
    """Push to the default branch queues one job per linked repository; repeats are reused."""
    session = MockSyncSession()
    copies = []
    for _ in range(2):
        ws_id, project_id = uuid.uuid4(), uuid.uuid4()
        session.add(Workspace(id=ws_id, name="WS"))
        integration = Integration(
            workspace_id=ws_id,
            type="github",
            config={"encrypted_token": encrypt_token("t")},
            enabled=True,
        )
        session.add(integration)
        repo = Repository(
            workspace_id=ws_id,
            project_id=project_id,
            integration_id=integration.id,
            remote_id="1",
            name="core",
            full_name="kontexa/core",
            default_branch="main",
            status="indexed",
        )
        session.add(repo)
        copies.append(repo)

    service = RepositorySyncService(
        db=session,  # type: ignore[arg-type]
        ws_service=WorkspaceService(db=session),  # type: ignore[arg-type]
    )
    assert await service.enqueue_for_push("kontexa/core", "refs/heads/feature") == 0
    assert await service.enqueue_for_push("kontexa/core", "refs/heads/main") == 2
    assert len(session.sync_jobs) == 2
    assert {j.trigger for j in session.sync_jobs.values()} == {"webhook"}
    assert all(r.status == "queued" for r in copies)

    # Duplicate delivery reuses the pending jobs instead of adding more.
    await service.enqueue_for_push("kontexa/core", "refs/heads/main")
    assert len(session.sync_jobs) == 2


def test_list_project_repositories_route() -> None:
    """The route requires a session and returns linked repositories with their internal ids."""
    from unittest.mock import AsyncMock, MagicMock

    from fastapi.testclient import TestClient

    from kontexa.api.deps import get_current_user, get_repository_sync_service
    from kontexa.core.config import Settings
    from kontexa.main import create_app

    ws, prj = uuid.uuid4(), uuid.uuid4()
    repo = Repository(
        id=uuid.uuid4(),
        workspace_id=ws,
        project_id=prj,
        remote_id="42",
        name="core",
        full_name="o/core",
        default_branch="main",
        status="indexed",
        created_at=datetime.now(UTC),
    )
    sync = MagicMock()
    sync.list_project_repositories = AsyncMock(return_value=[repo])
    app = create_app(Settings(_env_file=None, app_env="test"))  # type: ignore[call-arg]
    app.dependency_overrides[get_repository_sync_service] = lambda: sync
    client = TestClient(app)
    url = f"/api/v1/workspaces/{ws}/projects/{prj}/repositories"

    assert client.get(url).status_code == 401

    user = MagicMock(id=uuid.uuid4())
    app.dependency_overrides[get_current_user] = lambda: user
    res = client.get(url)
    assert res.status_code == 200
    body = res.json()
    got = [(r["id"], r["remote_id"], r["status"]) for r in body]
    assert got == [(str(repo.id), "42", "indexed")]
    sync.list_project_repositories.assert_awaited_once_with(
        workspace_id=ws, project_id=prj, user_id=user.id
    )
