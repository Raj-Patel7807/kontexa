"""Pydantic schemas and lifecycle contracts for Sprint 20 Agent Task Planning and Execution."""

import enum
import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from kontexa.schemas.code import CodeCitation


class TaskStatus(enum.StrEnum):
    """Lifecycle stages of an agent development task."""

    PLANNED = "planned"  # Plan formulated, awaiting user approval
    APPROVED = "approved"  # User approved plan, queued for execution
    EXECUTING = "executing"  # Sandbox workspace running patch generation & test loops
    REPAIRING = "repairing"  # Bounded self-repair attempt following test failure
    VERIFYING = "verifying"  # Independent test & static verification phase
    COMPLETED = "completed"  # Successfully generated and verified patch
    FAILED = "failed"  # Failed closed (test failures after repair attempts or safety violations)
    CANCELLED = "cancelled"  # Aborted by user


class PlannedStep(BaseModel):
    """Structured step within an agent execution plan."""

    step_number: int
    title: str
    description: str
    target_files: list[str] = Field(default_factory=list)
    risk_level: str = "low"  # low, medium, high


class TaskPlan(BaseModel):
    """Gated execution plan requiring human review prior to sandbox dispatch."""

    task_id: uuid.UUID
    task_goal: str
    plan_hash: str
    repository_id: uuid.UUID | None = None
    context_citations: list[CodeCitation] = Field(default_factory=list)
    steps: list[PlannedStep] = Field(default_factory=list)
    proposed_files_to_modify: list[str] = Field(default_factory=list)
    test_command: str
    max_repair_attempts: int = 2
    safety_notes: str


class SandboxExecutionLimits(BaseModel):
    """Resource boundaries applied to isolated execution."""

    max_cpu_percent: float = 80.0
    max_memory_mb: int = 512
    timeout_seconds: int = 30
    max_disk_mb: int = 100
    allow_network: bool = False
    blocked_patterns: list[str] = Field(
        default_factory=lambda: [
            "__pycache__",
            ".env",
            "id_rsa",
            "*.pem",
            "passwd",
            "shadow",
            "sudo",
            "rm -rf /",
        ]
    )


class TestRunOutcome(BaseModel):
    """Result of one verification check (currently static syntax checks, not test runs)."""

    __test__ = False

    attempt_number: int
    command: str
    exit_code: int
    passed: bool
    stdout: str
    stderr: str
    duration_ms: int


class GeneratedPatch(BaseModel):
    """Code patch produced in isolated sandbox."""

    file_path: str
    patch_diff: str
    new_content: str | None = None  # full file content, used to commit the draft PR
    base_commit: str | None = None


class AgentTaskCreateRequest(BaseModel):
    """Client request to formulate a plan for a development task."""

    task_goal: str = Field(min_length=5, max_length=2000, description="Goal of the task")
    repository_id: uuid.UUID | None = Field(default=None, description="Target repository ID")
    test_command: str = Field(
        default="pytest tests/",
        min_length=3,
        max_length=200,
        description="Target test verification command",
    )
    relevant_files: list[str] = Field(
        default_factory=list,
        description="Optional explicit file targets",
    )


class AgentTaskApproveRequest(BaseModel):
    """Approve a planned task and trigger execution in isolated sandbox."""

    plan_hash: str = Field(description="Must match exact computed plan_hash")
    max_repair_attempts: int = Field(default=2, ge=0, le=3)


class AgentTaskResponse(BaseModel):
    """Full state and observability representation of an agent development task."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    task_goal: str
    status: TaskStatus
    plan: TaskPlan
    approval_id: uuid.UUID | None = None
    patches: list[GeneratedPatch] = Field(default_factory=list)
    test_runs: list[TestRunOutcome] = Field(default_factory=list)
    repair_attempts_used: int = 0
    independent_verification_passed: bool = False
    summary: str | None = None
    created_at: datetime
    updated_at: datetime
    is_ready_for_pr: bool = False
