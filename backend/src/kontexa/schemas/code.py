"""Pydantic schemas for codebase intelligence, symbol lookups, and line range citations."""

import uuid

from pydantic import BaseModel, Field


class CodeCitation(BaseModel):
    """Accurate codebase citation linking directly to a file, commit, and line range."""

    repository_id: uuid.UUID
    repository_name: str
    file_path: str
    line_start: int
    line_end: int
    commit_sha: str
    symbols: list[str] = Field(default_factory=list)
    similarity_score: float
    snippet: str
    language: str


class CodeSearchRequest(BaseModel):
    """Natural language or symbol query for repository codebases."""

    query: str = Field(min_length=1, max_length=1000, description="Code search query or symbol")
    repository_id: uuid.UUID | None = Field(default=None, description="Optional repository filter")
    top_k: int = Field(default=5, ge=1, le=20, description="Number of results to retrieve")
    symbol_name: str | None = Field(default=None, description="Exact symbol lookup filter")


class CodeSearchResponse(BaseModel):
    """Ranked code citations and query metrics."""

    query: str
    citations: list[CodeCitation] = Field(default_factory=list)
    total_hits: int = 0


class CodeQuestionRequest(BaseModel):
    """Natural language question directed at the codebase (e.g. 'Where is auth handled?')."""

    question: str = Field(
        min_length=2, max_length=2000, description="Technical question regarding the codebase"
    )
    repository_id: uuid.UUID | None = Field(default=None, description="Optional target repository")
    top_k: int = Field(default=5, ge=1, le=15, description="Evidence chunk limit")


class CodeAnswerResponse(BaseModel):
    """Grounded answer citing exact files, line ranges, and commit SHAs."""

    question: str
    answer: str
    citations: list[CodeCitation] = Field(default_factory=list)
    commit_sha: str | None = None
    is_grounded: bool = True
