"""Durable background jobs and the event log that feeds real-time updates."""

import uuid
from datetime import datetime

from sqlalchemy import TIMESTAMP, BigInteger, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kontexa.database.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from kontexa.database.session import Base


class Job(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One unit of background work claimed by a worker under a renewable lease."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index(
            "idx_jobs_claim",
            "run_after",
            postgresql_where=text("status = 'queued'"),
        ),
        Index("idx_jobs_workspace", "workspace_id", "created_at"),
        # At most one waiting job per dedupe key; jobs with the same key never run in parallel.
        Index(
            "uq_jobs_queued_dedupe_key",
            "dedupe_key",
            unique=True,
            postgresql_where=text("status = 'queued'"),
        ),
        Index(
            "idx_jobs_running",
            "dedupe_key",
            postgresql_where=text("status = 'running'"),
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    dedupe_key: Mapped[str | None] = mapped_column(String(200))
    # queued | running | succeeded | failed | cancelled
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    run_after: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    locked_by: Mapped[str | None] = mapped_column(String(100))
    lease_expires_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)


class Event(Base):
    """Append-only activity. The id is the cursor for Server-Sent Events."""

    __tablename__ = "events"
    __table_args__ = (
        Index("idx_events_workspace", "workspace_id", "id"),
        Index("idx_events_repository", "repository_id"),
        Index("idx_events_task", "task_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE")
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class WorkerHeartbeat(Base):
    """A running worker process. Rows not seen for a minute belong to workers that are gone."""

    __tablename__ = "worker_heartbeats"

    worker_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    seen_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    concurrency: Mapped[int] = mapped_column(Integer, nullable=False)
