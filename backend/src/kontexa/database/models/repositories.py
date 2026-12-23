"""Repositories and their code index: files, symbols, edges and retrieval chunks."""

import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    TIMESTAMP,
    Boolean,
    Computed,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kontexa.database.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from kontexa.database.session import Base

EMBEDDING_DIMENSION = 1536


def _repository_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )


class Repository(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A GitHub repository connected to a workspace, with its indexing state."""

    __tablename__ = "repositories"
    __table_args__ = (
        UniqueConstraint("workspace_id", "full_name", name="uq_repositories_workspace_full_name"),
        Index("idx_repositories_full_name", "full_name"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    private: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    default_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    # The branch that is indexed and used as the base of agent tasks.
    branch: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str | None] = mapped_column(String(50))

    # See repositories/progress.py for the states and what moves a repository between them.
    index_status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    index_error: Mapped[str | None] = mapped_column(Text)
    index_warning: Mapped[str | None] = mapped_column(Text)
    indexed_commit: Mapped[str | None] = mapped_column(String(64))
    indexed_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    # Incremented by every completed index run; part of retrieval cache keys.
    index_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    # Counters of the current or last index run, written by the worker as it goes.
    index_progress: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    file_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    symbol_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # User overrides: install_command, test_command, auto_review
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class RepositoryFile(UUIDPrimaryKeyMixin, Base):
    """One indexed text file. `references` keeps raw calls/imports so edges can be rebuilt."""

    __tablename__ = "repository_files"
    __table_args__ = (
        UniqueConstraint("repository_id", "path", name="uq_repository_files_repository_path"),
    )

    repository_id: Mapped[uuid.UUID] = _repository_fk()
    path: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(30), nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, deferred=True)
    references: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, deferred=True)


class CodeSymbol(UUIDPrimaryKeyMixin, Base):
    """A function, class, method or type extracted from the syntax tree."""

    __tablename__ = "code_symbols"
    __table_args__ = (
        Index("idx_code_symbols_file", "file_id"),
        Index("idx_code_symbols_name", "repository_id", text("lower(name)")),
        Index("idx_code_symbols_parent", "parent_id"),
    )

    repository_id: Mapped[uuid.UUID] = _repository_fk()
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("code_symbols.id", ondelete="CASCADE")
    )
    # Order within the file as parsed; RepositoryFile.references point to it.
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    qualified_name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    signature: Mapped[str] = mapped_column(Text, nullable=False, default="")
    docstring: Mapped[str | None] = mapped_column(Text)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    # PageRank over resolved calls, scaled so the most referenced symbol is 1.0.
    importance: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class CodeEdge(UUIDPrimaryKeyMixin, Base):
    """A resolved relation between code locations, or an import of an external package."""

    __tablename__ = "code_edges"
    __table_args__ = (
        Index("idx_code_edges_source_file", "source_file_id"),
        Index("idx_code_edges_target_file", "target_file_id"),
        Index("idx_code_edges_source_symbol", "source_symbol_id"),
        Index("idx_code_edges_target_symbol", "target_symbol_id"),
        Index("idx_code_edges_repository_kind", "repository_id", "kind"),
    )

    repository_id: Mapped[uuid.UUID] = _repository_fk()
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # calls | imports | inherits
    source_file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False
    )
    source_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("code_symbols.id", ondelete="CASCADE")
    )
    target_file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repository_files.id", ondelete="CASCADE")
    )
    target_symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("code_symbols.id", ondelete="CASCADE")
    )
    target_name: Mapped[str] = mapped_column(Text, nullable=False)
    line: Mapped[int] = mapped_column(Integer, nullable=False)
    # 1.0 when the target is certain; lower when it was matched by name only.
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)


class CodeChunk(UUIDPrimaryKeyMixin, Base):
    """A retrievable slice of a file, aligned to symbols where possible.

    Vector search always filters by repository and scans those rows exactly. An approximate index
    would span all tenants and lose matches when the filter is applied afterwards.
    """

    __tablename__ = "code_chunks"
    __table_args__ = (
        Index("idx_code_chunks_file", "file_id", "start_line"),
        Index("idx_code_chunks_hash", "repository_id", "content_hash"),
        Index("idx_code_chunks_symbol", "symbol_id"),
        Index("idx_code_chunks_search", "search_vector", postgresql_using="gin"),
    )

    repository_id: Mapped[uuid.UUID] = _repository_fk()
    file_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repository_files.id", ondelete="CASCADE"), nullable=False
    )
    symbol_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("code_symbols.id", ondelete="SET NULL")
    )
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    search_text: Mapped[str] = mapped_column(Text, nullable=False)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple', search_text)", persisted=True)
    )
    # NULL when the embedding provider was unavailable; the next index run fills it in.
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSION))
