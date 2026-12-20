"""Code analysis runs (explain, bugs, tests, review) and their findings."""

import uuid
from datetime import datetime

from sqlalchemy import TIMESTAMP, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kontexa.database.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from kontexa.database.session import Base


class AnalysisRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One analysis request, executed by the worker."""

    __tablename__ = "analysis_runs"
    __table_args__ = (Index("idx_analysis_runs_repository", "repository_id", "kind", "created_at"),)

    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # explain|bugs|tests|review
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="queued")
    target: Mapped[dict] = mapped_column(JSONB, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSONB)
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))


class AnalysisFinding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A defect or review comment anchored to a line range."""

    __tablename__ = "analysis_findings"
    __table_args__ = (
        Index("idx_analysis_findings_run", "run_id"),
        Index("idx_analysis_findings_repository", "repository_id", "status"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), nullable=False)  # static | model | both
    rule_id: Mapped[str | None] = mapped_column(String(50))
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    # open | resolved | dismissed
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open")
    # Outcome of a deeper investigation: status, verdict, summary, evidence, fix.
    investigation: Mapped[dict | None] = mapped_column(JSONB)
