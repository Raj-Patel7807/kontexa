"""Agent tasks: plan versions, approvals, executions and the resulting pull request."""

import uuid
from datetime import datetime

from sqlalchemy import (
    TIMESTAMP,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kontexa.database.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from kontexa.database.session import Base


def _task_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )


class Task(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A development task. `status` follows the transitions in kontexa.tasks.state."""

    __tablename__ = "tasks"
    __table_args__ = (
        Index("idx_tasks_workspace", "workspace_id", "created_at"),
        Index("idx_tasks_repository", "repository_id", "created_at"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)  # prompt | issue | finding
    issue_number: Mapped[int | None] = mapped_column(Integer)
    finding_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_findings.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="planning")
    error: Mapped[str | None] = mapped_column(Text)
    # Set once the work is published.
    branch_name: Mapped[str | None] = mapped_column(String(255))
    pr_number: Mapped[int | None] = mapped_column(Integer)
    pr_url: Mapped[str | None] = mapped_column(Text)


class TaskPlan(UUIDPrimaryKeyMixin, Base):
    """An immutable plan version. Approvals reference its hash."""

    __tablename__ = "task_plans"
    __table_args__ = (UniqueConstraint("task_id", "version", name="uq_task_plans_task_version"),)

    task_id: Mapped[uuid.UUID] = _task_fk()
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    base_commit: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    feedback: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class TaskApproval(UUIDPrimaryKeyMixin, Base):
    """A human decision: on a plan (action 'plan') or on publishing a patch ('publish')."""

    __tablename__ = "task_approvals"
    __table_args__ = (Index("idx_task_approvals_task", "task_id"),)

    task_id: Mapped[uuid.UUID] = _task_fk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(10), nullable=False)
    decision: Mapped[str] = mapped_column(String(10), nullable=False)  # approved | rejected
    # The exact plan hash or patch hash the decision covers.
    subject_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class TaskExecution(UUIDPrimaryKeyMixin, Base):
    """One run of an approved plan. The patch is stored so any worker can publish it."""

    __tablename__ = "task_executions"
    __table_args__ = (UniqueConstraint("task_id", "number", name="uq_task_executions_task_number"),)

    task_id: Mapped[uuid.UUID] = _task_fk()
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_plans.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    patch: Mapped[str | None] = mapped_column(Text)
    patch_hash: Mapped[str | None] = mapped_column(String(64))
    files: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # Every sandbox run in order: command, status, exit_code, duration_ms, output, attempt.
    test_runs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    repair_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    verification: Mapped[dict | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    finished_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
