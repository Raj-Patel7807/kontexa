"""Pydantic schemas for Sprint 21 GitHub Branch and Draft Pull Request Workflow."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DraftPRReviewSummary(BaseModel):
    """Pre-flight review bundle displayed to the user prior to draft PR creation approval."""

    task_id: uuid.UUID
    task_goal: str
    repository_id: uuid.UUID
    repository_full_name: str
    base_branch: str
    proposed_branch: str
    changed_files: list[str] = Field(default_factory=list)
    unified_diff: str
    test_runs_passed: bool
    test_summary: str
    approval_required: bool = True
    draft: bool = True


class CreateDraftPRRequest(BaseModel):
    """User-approved request to push branch and open draft pull request on GitHub."""

    task_id: uuid.UUID
    repository_id: uuid.UUID
    title: str = Field(min_length=5, max_length=200, description="Pull request title")
    body: str = Field(min_length=5, max_length=10000, description="Pull request description body")
    proposed_branch: str = Field(
        min_length=3,
        max_length=100,
        description="Target head branch name (e.g. 'kontexa/fix-auth-rate-limit')",
    )
    base_branch: str | None = Field(default=None, description="Target base branch (default: main)")
    plan_hash: str = Field(description="Immutable plan hash binding approval to execution")


class DraftPRResponse(BaseModel):
    """Result of draft PR creation on GitHub."""

    pr_id: int
    pr_number: int
    title: str
    html_url: str
    head_branch: str
    base_branch: str
    draft: bool
    state: str  # "open"
    repository_full_name: str
    task_id: uuid.UUID
    created_at: datetime
    audit_id: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
