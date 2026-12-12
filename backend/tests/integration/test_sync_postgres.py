"""Repository sync cleanup of derived chunks against a real, migrated PostgreSQL database.

Skipped unless KONTEXA_TEST_DATABASE_URL points at a disposable migrated database.
"""

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from kontexa.database.models.documents import Document, DocumentChunk, DocumentVersion
from kontexa.database.models.projects import Project
from kontexa.database.models.repositories import Repository
from kontexa.database.models.workspaces import Workspace
from kontexa.services.sync import RepositorySyncService

DB_URL = os.environ.get("KONTEXA_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="KONTEXA_TEST_DATABASE_URL not set")


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(str(DB_URL))
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()


async def _doc(db: AsyncSession, ws: uuid.UUID, prj: uuid.UUID, title: str, versions: int) -> list:
    doc = Document(workspace_id=ws, project_id=prj, title=title)
    db.add(doc)
    await db.flush()
    ids = []
    for n in range(versions):
        version = DocumentVersion(document_id=doc.id, content=f"v{n}")
        db.add(version)
        await db.flush()
        db.add(DocumentChunk(document_version_id=version.id, chunk_index=0, content=f"v{n}"))
        ids.append(version.id)
    await db.flush()
    return [doc.id, *ids]


async def _chunk_contents(db: AsyncSession, doc_id: uuid.UUID) -> list[str]:
    stmt = (
        select(DocumentChunk.content)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.document_version_id)
        .where(DocumentVersion.document_id == doc_id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def test_resync_prunes_old_chunks_and_deletes_removed_files(db: AsyncSession) -> None:
    ws, prj = uuid.uuid4(), uuid.uuid4()
    db.add(Workspace(id=ws, name="Sync Test", slug=f"sync-{ws.hex[:12]}"))
    await db.flush()
    db.add(Project(id=prj, workspace_id=ws, name="P", slug="p"))
    await db.flush()
    repo = Repository(
        workspace_id=ws,
        project_id=prj,
        remote_id="1",
        name="core",
        full_name="o/core",
        default_branch="main",
    )
    db.add(repo)
    await db.flush()
    kept_doc, _, latest = await _doc(db, ws, prj, "core/a.py", versions=2)
    gone_doc, _ = await _doc(db, ws, prj, "core/gone.py", versions=1)
    other_repo_doc, _ = await _doc(db, ws, prj, "elsewhere/gone.py", versions=1)

    try:
        service = RepositorySyncService(db=db, ws_service=MagicMock())
        await service._prune_old_chunks(kept_doc, latest)
        await service._delete_removed_files(repo, {"gone.py"})
        await db.flush()

        assert await _chunk_contents(db, kept_doc) == ["v1"]
        assert await db.get(Document, gone_doc, populate_existing=True) is None
        remaining = await db.scalar(
            select(func.count())
            .select_from(DocumentVersion)
            .where(DocumentVersion.document_id == gone_doc)
        )
        assert remaining == 0  # versions and chunks cascade with the document
        assert await _chunk_contents(db, other_repo_doc) == ["v0"]
    finally:
        await db.rollback()
        await db.execute(delete(Workspace).where(Workspace.id == ws))
        await db.commit()


async def test_list_project_repositories_is_scoped_and_skips_deleted(db: AsyncSession) -> None:
    ws, prj, other_prj = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    db.add(Workspace(id=ws, name="List Test", slug=f"list-{ws.hex[:12]}"))
    await db.flush()
    db.add_all(
        [
            Project(id=prj, workspace_id=ws, name="P", slug="p"),
            Project(id=other_prj, workspace_id=ws, name="Q", slug="q"),
        ]
    )
    await db.flush()

    def repo(project: uuid.UUID, name: str, deleted: bool = False) -> Repository:
        return Repository(
            workspace_id=ws,
            project_id=project,
            remote_id=name,
            name=name,
            full_name=f"o/{name}",
            default_branch="main",
            deleted_at=datetime.now(UTC) if deleted else None,
        )

    db.add_all([repo(prj, "kept"), repo(prj, "removed", deleted=True), repo(other_prj, "other")])
    await db.flush()

    try:
        ws_service = MagicMock()
        ws_service.require_workspace_access = AsyncMock()
        service = RepositorySyncService(db=db, ws_service=ws_service)
        repos = await service.list_project_repositories(ws, prj, uuid.uuid4())

        assert [r.full_name for r in repos] == ["o/kept"]
        ws_service.require_workspace_access.assert_awaited_once()
    finally:
        await db.rollback()
        await db.execute(delete(Workspace).where(Workspace.id == ws))
        await db.commit()
