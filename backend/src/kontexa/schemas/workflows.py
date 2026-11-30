"""Pydantic request and response schemas for Sprint 18 Developer Intelligence Workflows."""

import enum
import uuid
from typing import Any

from pydantic import BaseModel, Field

from kontexa.schemas.code import CodeCitation


class WorkflowType(enum.StrEnum):
    """Supported developer intelligence workflow types."""

    EXPLAIN_CODE = "explain_code"
    EXPLAIN_ARCHITECTURE = "explain_architecture"
    INVESTIGATE_BUG = "investigate_bug"
    SUGGEST_TESTS = "suggest_tests"
    REVIEW_DIFF = "review_diff"


class ConfidenceLevel(enum.StrEnum):
    """Categorization of confidence based on evidence quality and context completeness."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNCERTAIN = "uncertain"


class ExplainCodeRequest(BaseModel):
    """Input parameters for explaining selected code or a specific file."""

    code_snippet: str = Field(
        min_length=5,
        max_length=15000,
        description="The source code snippet or function to analyze",
    )
    file_path: str | None = Field(
        default=None,
        description="Optional file path to correlate with repository context",
    )
    line_start: int | None = Field(
        default=None,
        description="Starting line number in the source file",
    )
    line_end: int | None = Field(
        default=None,
        description="Ending line number in the source file",
    )
    repository_id: uuid.UUID | None = Field(
        default=None,
        description="Target connected repository identifier",
    )


class ExplainArchitectureRequest(BaseModel):
    """Input parameters for architectural system explanations."""

    subsystem_or_topic: str = Field(
        min_length=2,
        max_length=500,
        description="Subsystem, layer, or topic (e.g. 'Authentication & Session Flow')",
    )
    repository_id: uuid.UUID | None = Field(
        default=None,
        description="Target connected repository identifier",
    )
    depth: str = Field(
        default="standard",
        description="Analysis depth: 'high_level', 'standard', or 'in_depth'",
    )


class InvestigateBugRequest(BaseModel):
    """Input parameters for structured bug investigation."""

    error_message_or_trace: str = Field(
        min_length=5,
        max_length=15000,
        description="Error message, stack trace, or incident summary",
    )
    observed_behavior: str = Field(
        min_length=5,
        max_length=4000,
        description="Observed behavior vs expected behavior",
    )
    relevant_files: list[str] = Field(
        default_factory=list,
        description="Optional list of file paths to inspect primarily",
    )
    repository_id: uuid.UUID | None = Field(
        default=None,
        description="Target connected repository identifier",
    )


class SuggestTestsRequest(BaseModel):
    """Input parameters for suggesting unit and integration test strategies."""

    target_file_or_symbol: str = Field(
        min_length=2,
        max_length=500,
        description="Path to the file or symbol name needing test coverage",
    )
    source_code: str | None = Field(
        default=None,
        max_length=15000,
        description="Optional inline source code if newly authored",
    )
    framework: str | None = Field(
        default=None,
        description="Target test framework (e.g. pytest, jest, vitest)",
    )
    repository_id: uuid.UUID | None = Field(
        default=None,
        description="Target connected repository identifier",
    )


class ReviewDiffRequest(BaseModel):
    """Input parameters for git diff security, performance, and correctness review."""

    diff_content: str = Field(
        min_length=5,
        max_length=25000,
        description="Git diff patch text (`git diff` format)",
    )
    commit_or_pr_title: str | None = Field(
        default=None,
        max_length=200,
        description="Optional commit message or PR title for context",
    )
    repository_id: uuid.UUID | None = Field(
        default=None,
        description="Target connected repository identifier",
    )


class StaticAnalysisFinding(BaseModel):
    """Honest reporting of static AST or regex checks performed before LLM synthesis."""

    tool_name: str
    rule_or_check: str
    severity: str  # "info", "warning", "error"
    file_path: str | None = None
    line_number: int | None = None
    message: str


class WorkflowResultResponse(BaseModel):
    """Standardized response contract for all developer intelligence workflows."""

    workflow_type: WorkflowType
    summary: str
    detailed_analysis: str
    verified_evidence: list[str] = Field(
        default_factory=list,
        description="Statements backed directly by cited source code or static checks",
    )
    hypotheses: list[str] = Field(
        default_factory=list,
        description="Inferred or speculative conclusions requiring developer verification",
    )
    citations: list[CodeCitation] = Field(
        default_factory=list,
        description="Exact file and line range citations from repository context",
    )
    static_findings: list[StaticAnalysisFinding] = Field(
        default_factory=list,
        description="Honest static analysis results executed locally without LLM hallucination",
    )
    confidence: ConfidenceLevel
    uncertainty_notes: str | None = Field(
        default=None,
        description="Clear disclosure of missing information, unindexed files, or limitations",
    )
    metadata: dict[str, Any] = Field(default_factory=dict)
