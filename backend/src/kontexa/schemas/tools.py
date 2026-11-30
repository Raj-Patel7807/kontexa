"""Pydantic schemas and risk tier models for Sprint 19 Tool Registry and Human Approvals."""

import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ToolRiskTier(enum.StrEnum):
    """Categorization of tool execution risk level and authorization requirements."""

    READ_ONLY = "read_only"  # Safe inspection (repo tree, code lookup, status)
    LOW_RISK = "low_risk"  # Cache warm, local formatting probe
    WRITE_APPROVAL_REQUIRED = "write_approval_required"  # File edits, PR creation, config changes
    CRITICAL = "critical"  # Deployment, credential mutation, repo deletion


class ToolActionType(enum.StrEnum):
    """Classification of whether the tool performs read-only inspection or mutating writes."""

    READ = "read"
    WRITE = "write"


class ToolDefinition(BaseModel):
    """Metadata, JSON schema, and execution policy describing a registered tool."""

    name: str = Field(description="Unique tool identifier name")
    description: str = Field(description="Human and LLM readable explanation of tool capabilities")
    action_type: ToolActionType = Field(description="Classification: read or write")
    risk_tier: ToolRiskTier = Field(description="Risk categorization level")
    parameters_schema: dict[str, Any] = Field(
        description="JSON Schema for input argument validation"
    )
    timeout_seconds: int = Field(default=30, ge=1, le=300, description="Execution timeout ceiling")
    requires_approval: bool = Field(
        default=False, description="True if write or high risk requires prior human approval"
    )


class ToolExecutionRequest(BaseModel):
    """Client request to execute a registered tool."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    approval_id: uuid.UUID | None = Field(
        default=None,
        description="Required for write actions: ID of approved, unexpired Approval record",
    )


class ToolExecutionResponse(BaseModel):
    """Result of a tool execution run."""

    run_id: uuid.UUID
    tool_name: str
    status: str  # "completed", "failed", "approval_required"
    output: Any | None = None
    error: str | None = None
    requires_approval: bool = False
    approval_id: uuid.UUID | None = None
    plan_hash: str | None = None
    execution_time_ms: int = 0


class ApprovalStatus(enum.StrEnum):
    """Lifecycle state of an action approval."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalRequestCreate(BaseModel):
    """Create a human approval record for a planned write action."""

    tool_name: str
    action_summary: str = Field(min_length=5, max_length=1000)
    action_payload: dict[str, Any] = Field(description="Exact tool arguments requiring approval")
    expires_in_minutes: int = Field(default=60, ge=5, le=1440)


class ApprovalDecisionRequest(BaseModel):
    """Approve or reject a pending approval."""

    decision: ApprovalStatus  # "approved" or "rejected"
    decision_reason: str | None = Field(default=None, max_length=1000)


class ApprovalResponse(BaseModel):
    """Complete representation of an approval record."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    agent_run_id: uuid.UUID | None = None
    requested_by_user_id: uuid.UUID | None = None
    approved_by_user_id: uuid.UUID | None = None
    tool_name: str
    action_summary: str
    action_payload: dict[str, Any]
    plan_hash: str
    status: ApprovalStatus
    decision_reason: str | None = None
    expires_at: datetime
    created_at: datetime
    is_expired: bool = False

    model_config = {"from_attributes": True}
