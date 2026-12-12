"""Integration test for database session factory initialization."""

from pathlib import Path

import pytest

import kontexa.database.models  # noqa: F401 - importing the registry populates Base metadata
from kontexa.database.session import AsyncSessionLocal, Base, engine


@pytest.mark.asyncio
async def test_database_engine_and_session_initialization() -> None:
    """Verify SQLAlchemy engine and session factory are instantiated properly."""
    assert engine is not None
    async with AsyncSessionLocal() as session:
        assert session is not None


def test_all_schema_tables_are_registered() -> None:
    """Verify Alembic can discover every table through the central model registry."""
    assert set(Base.metadata.tables) == {
        "users",
        "user_sessions",
        "workspaces",
        "workspace_members",
        "workspace_invitations",
        "projects",
        "conversations",
        "messages",
        "message_parts",
        "documents",
        "document_versions",
        "document_chunks",
        "integrations",
        "memory_entries",
        "tools",
        "agent_runs",
        "sync_jobs",
        "approvals",
        "repositories",
        "ai_providers",
        "ai_models",
        "ai_usage",
        "audit_logs",
        "context_nodes",
        "context_edges",
    }


def test_aiven_schema_includes_every_registered_table() -> None:
    """Verify manual Aiven provisioning stays aligned with the ORM model registry."""
    schema_path = Path(__file__).resolve().parents[3] / "infrastructure" / "database" / "schema.sql"
    schema = schema_path.read_text(encoding="utf-8")

    assert "CREATE EXTENSION IF NOT EXISTS vector;" in schema
    for table_name in Base.metadata.tables:
        assert f"CREATE TABLE {table_name} (" in schema


async def test_get_db_commits_on_success_and_rolls_back_on_error() -> None:
    """Regression: get_db never committed, so flush-only services lost their writes."""
    from unittest.mock import AsyncMock, MagicMock, patch

    from kontexa.database import session as session_module

    def fake_factory() -> MagicMock:
        db = MagicMock()
        db.commit = AsyncMock()
        db.rollback = AsyncMock()
        db.__aenter__ = AsyncMock(return_value=db)
        db.__aexit__ = AsyncMock(return_value=None)
        sessions.append(db)
        return db

    sessions: list[MagicMock] = []
    with patch.object(session_module, "AsyncSessionLocal", fake_factory):
        gen = session_module.get_db()
        await gen.__anext__()
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()
        sessions[0].commit.assert_awaited_once()
        sessions[0].rollback.assert_not_awaited()

        gen = session_module.get_db()
        await gen.__anext__()
        with pytest.raises(RuntimeError):
            await gen.athrow(RuntimeError("route failed"))
        sessions[1].rollback.assert_awaited_once()
        sessions[1].commit.assert_not_awaited()
