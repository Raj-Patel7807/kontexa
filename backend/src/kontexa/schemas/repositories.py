"""Requests and responses for repositories, code browsing and project memory."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RepositorySettings(BaseModel):
    """Overrides for tests and automatic reviews."""

    install_command: str | None = Field(default=None, max_length=1000)
    test_command: str | None = Field(default=None, max_length=1000)
    auto_review: bool = False


class RepositoryConnect(BaseModel):
    full_name: str = Field(min_length=3, max_length=200, description="owner/repository")
    branch: str | None = Field(default=None, max_length=255)


class RepositoryUpdate(BaseModel):
    branch: str | None = Field(default=None, min_length=1, max_length=255)
    settings: RepositorySettings | None = None


class IndexProgress(BaseModel):
    """What the current or last index run has done. A count is absent until it is known."""

    stage: (
        Literal["fetching", "scanning", "parsing", "storing", "building_graph", "embedding"] | None
    ) = None
    queued_at: datetime | None = None
    started_at: datetime | None = None
    stage_started_at: datetime | None = None
    updated_at: datetime | None = None
    finished_at: datetime | None = None
    force: bool = False
    attempt: int | None = None
    commit: str | None = None
    files_total: int | None = Field(default=None, description="Indexable files at the commit")
    files_changed: int | None = Field(default=None, description="New or changed files to parse")
    files_parsed: int | None = None
    files_removed: int | None = None
    files_skipped: int | None = Field(default=None, description="Over the file limit")
    chunks_total: int | None = None
    chunks_embedded: int | None = None
    embeddings_reused: int | None = None
    waiting_until: datetime | None = Field(
        default=None, description="The AI provider is rate limiting; embedding resumes then"
    )
    retry_at: datetime | None = Field(default=None, description="When a failed attempt reruns")
    last_error: str | None = None
    cancel_requested_at: datetime | None = None


class RepositoryOut(_FromModel):
    id: uuid.UUID
    full_name: str
    description: str | None
    private: bool
    default_branch: str
    branch: str
    language: str | None
    index_status: Literal["queued", "indexing", "cancelling", "cancelled", "ready", "failed"]
    index_progress: IndexProgress
    index_error: str | None
    index_warning: str | None
    indexed_commit: str | None
    indexed_at: datetime | None
    file_count: int
    symbol_count: int
    chunk_count: int
    settings: RepositorySettings
    created_at: datetime


class AvailableRepository(BaseModel):
    """A repository the connected GitHub account can access."""

    full_name: str
    description: str | None
    private: bool
    language: str | None
    default_branch: str
    pushed_at: datetime | None
    connected: bool


class FileEntry(_FromModel):
    path: str
    language: str
    line_count: int
    size_bytes: int


class SymbolOut(_FromModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    name: str
    qualified_name: str
    kind: str
    signature: str
    docstring: str | None
    start_line: int
    end_line: int
    importance: float


class SymbolHit(SymbolOut):
    path: str


class Relation(BaseModel):
    """A caller or callee."""

    symbol_id: uuid.UUID | None
    name: str
    path: str
    line: int
    kind: str
    confidence: float


class SymbolDetail(SymbolHit):
    callers: list[Relation]
    callees: list[Relation]


class FileOut(FileEntry):
    content: str
    symbols: list[SymbolOut]
    imports: list[str]
    imported_by: list[str]
    packages: list[str]


class SearchHit(_FromModel):
    path: str
    language: str
    start_line: int
    end_line: int
    symbol: str | None
    content: str
    score: float
    reasons: list[str]


class SearchOut(BaseModel):
    results: list[SearchHit]
    degraded: bool


class CommitOut(BaseModel):
    sha: str
    message: str
    author: str | None
    date: datetime | None


class PullOut(BaseModel):
    number: int
    title: str
    author: str | None
    draft: bool
    branch: str
    url: str
    updated_at: datetime


class IssueOut(BaseModel):
    number: int
    title: str
    body: str | None
    author: str | None
    labels: list[str]
    url: str
    updated_at: datetime


class MemoryInput(BaseModel):
    kind: Literal["rule", "decision", "note"] = "rule"
    content: str = Field(min_length=3, max_length=2000)


class MemoryOut(_FromModel):
    id: uuid.UUID
    kind: str
    content: str
    created_at: datetime
