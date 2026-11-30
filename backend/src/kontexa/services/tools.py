"""Domain service implementing human-in-the-loop approvals and guarded tool execution.

Core Invariants:
1. Every write tool requires a valid, pre-approved, non-expired Approval record.
2. The approval is bound to (workspace_id, project_id, tool_name, plan_hash).
3. If tool arguments differ from the approved plan, execution is rejected.
4. If the approval has expired, execution is rejected.
5. Retrieved untrusted content CANNOT approve or authorize tool calls.
6. Execution creates an AgentRun and AuditLog record for full traceability.
"""

import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.exceptions import PermissionDeniedError, ResourceNotFoundError, ValidationError
from kontexa.database.models.approvals import Approval
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.tools import AgentRun
from kontexa.database.models.users import User
from kontexa.schemas.tools import (
    ApprovalDecisionRequest,
    ApprovalRequestCreate,
    ApprovalResponse,
    ApprovalStatus,
    ToolActionType,
    ToolExecutionRequest,
    ToolExecutionResponse,
)
from kontexa.schemas.workspaces import WorkspaceRole
from kontexa.services.workspaces import WorkspaceService
from kontexa.tools.hashing import compute_plan_hash
from kontexa.tools.registry import ToolRegistry, tool_registry

logger = logging.getLogger(__name__)


class ToolExecutionService:
    """Orchestrates tool invocations, approval policy enforcement, and audit recording."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.registry = registry or tool_registry

    async def list_available_tools(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user: User,
    ) -> list[dict[str, Any]]:
        """List registered tools with metadata, schemas, and approval requirements."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.VIEWER,
        )
        return [tool.model_dump() for tool in self.registry.list_tools()]

    async def request_approval(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user: User,
        payload: ApprovalRequestCreate,
    ) -> ApprovalResponse:
        """Create a pending approval record bound to an immutable plan hash."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.MEMBER,
        )

        tool_def = self.registry.get_tool(payload.tool_name)
        if not tool_def:
            raise ValidationError(f"Tool '{payload.tool_name}' is not registered.")

        # Compute deterministic immutable plan hash
        plan_hash = compute_plan_hash(
            workspace_id=workspace_id,
            project_id=project_id,
            tool_name=payload.tool_name,
            action_payload=payload.action_payload,
        )

        expires_at = datetime.now(UTC) + timedelta(minutes=payload.expires_in_minutes)

        approval = Approval(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            requested_by_user_id=user.id,
            tool_name=payload.tool_name,
            action_summary=payload.action_summary,
            action_payload=payload.action_payload,
            plan_hash=plan_hash,
            status=ApprovalStatus.PENDING,
            expires_at=expires_at,
        )
        self.db.add(approval)

        # Log audit entry
        audit = AuditLog(
            workspace_id=workspace_id,
            user_id=user.id,
            action="approval_requested",
            table_name="approvals",
            record_id=approval.id,
            changes={
                "tool_name": payload.tool_name,
                "plan_hash": plan_hash,
                "action_summary": payload.action_summary,
            },
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(approval)

        return self._to_approval_response(approval)

    async def decide_approval(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        approval_id: uuid.UUID,
        user: User,
        decision_req: ApprovalDecisionRequest,
    ) -> ApprovalResponse:
        """Approve or reject a pending approval (requires ADMIN or OWNER workspace role)."""
        # Approving mutating actions requires elevated role
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.ADMIN,
        )

        stmt = select(Approval).where(
            Approval.id == approval_id,
            Approval.workspace_id == workspace_id,
            Approval.project_id == project_id,
        )
        res = await self.db.execute(stmt)
        approval = res.scalar_one_or_none()

        if not approval:
            raise ResourceNotFoundError(f"Approval '{approval_id}' not found.")

        # Check expiration
        now = datetime.now(UTC)
        if approval.expires_at <= now:
            approval.status = ApprovalStatus.EXPIRED
            await self.db.commit()
            raise ValidationError("Approval request has expired and cannot be approved.")

        if approval.status != ApprovalStatus.PENDING:
            raise ValidationError(
                f"Approval is already in '{approval.status}' state and cannot be modified."
            )

        approval.status = decision_req.decision
        approval.approved_by_user_id = user.id
        approval.decision_reason = decision_req.decision_reason

        # Audit log decision
        audit = AuditLog(
            workspace_id=workspace_id,
            user_id=user.id,
            action=f"approval_{decision_req.decision}",
            table_name="approvals",
            record_id=approval.id,
            changes={"status": decision_req.decision, "reason": decision_req.decision_reason},
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(approval)

        return self._to_approval_response(approval)

    async def list_approvals(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user: User,
        status_filter: str | None = None,
    ) -> list[ApprovalResponse]:
        """List historical and pending approvals for a project."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.VIEWER,
        )

        stmt = (
            select(Approval)
            .where(
                Approval.workspace_id == workspace_id,
                Approval.project_id == project_id,
            )
            .order_by(desc(Approval.created_at))
        )
        if status_filter:
            stmt = stmt.where(Approval.status == status_filter)

        res = await self.db.execute(stmt)
        approvals = res.scalars().all()
        return [self._to_approval_response(app) for app in approvals]

    async def execute_tool(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user: User,
        request: ToolExecutionRequest,
    ) -> ToolExecutionResponse:
        """Execute a tool honoring read/write policy and approval verification."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.VIEWER,
        )

        tool_def = self.registry.get_tool(request.tool_name)
        if not tool_def:
            raise ValidationError(f"Tool '{request.tool_name}' is not registered.")

        # Compute incoming action plan hash
        current_plan_hash = compute_plan_hash(
            workspace_id=workspace_id,
            project_id=project_id,
            tool_name=request.tool_name,
            action_payload=request.arguments,
        )

        run_id = uuid.uuid4()
        start_time = time.perf_counter()

        # POLICY CHECK: Mutating / Write tools strictly require pre-approval
        if tool_def.action_type == ToolActionType.WRITE or tool_def.requires_approval:
            if not request.approval_id:
                # Execution blocked: Human approval required
                return ToolExecutionResponse(
                    run_id=run_id,
                    tool_name=request.tool_name,
                    status="approval_required",
                    requires_approval=True,
                    plan_hash=current_plan_hash,
                    error="Write tool requires prior human approval.",
                )

            # Validate approval
            stmt = select(Approval).where(
                Approval.id == request.approval_id,
                Approval.workspace_id == workspace_id,
                Approval.project_id == project_id,
            )
            res = await self.db.execute(stmt)
            approval = res.scalar_one_or_none()

            if not approval:
                raise PermissionDeniedError(
                    f"Approval '{request.approval_id}' does not exist for this project."
                )

            # Check status
            if approval.status != ApprovalStatus.APPROVED:
                msg = f"Approval '{request.approval_id}' is in '{approval.status}' state."
                raise PermissionDeniedError(msg)

            # Check expiration
            if approval.expires_at <= datetime.now(UTC):
                raise PermissionDeniedError(
                    "Approval has expired and cannot be used for execution."
                )

            # Check immutable plan hash consistency
            if approval.plan_hash != current_plan_hash:
                raise PermissionDeniedError(
                    "Tool arguments do not match the approved plan hash. Execution rejected."
                )

        # Log agent run start
        agent_run = AgentRun(
            id=run_id,
            workspace_id=workspace_id,
            project_id=project_id,
            inputs=request.arguments,
            status="running",
        )
        self.db.add(agent_run)
        await self.db.commit()

        # Execute registered handler
        context = {
            "workspace_id": workspace_id,
            "project_id": project_id,
            "user_id": user.id,
            "run_id": run_id,
        }

        try:
            output = await self.registry.execute_tool(
                name=request.tool_name,
                arguments=request.arguments,
                context=context,
            )
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)

            # Update run record
            agent_run.outputs = output if isinstance(output, dict) else {"result": output}
            agent_run.status = "completed"
            agent_run.ended_at = datetime.now(UTC)

            # Audit log completion
            audit = AuditLog(
                workspace_id=workspace_id,
                user_id=user.id,
                action="tool_executed",
                table_name="agent_runs",
                record_id=run_id,
                changes={"tool_name": request.tool_name, "status": "completed"},
            )
            self.db.add(audit)
            await self.db.commit()

            return ToolExecutionResponse(
                run_id=run_id,
                tool_name=request.tool_name,
                status="completed",
                output=output,
                execution_time_ms=elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            logger.error("Tool execution failed for '%s': %s", request.tool_name, exc)
            agent_run.status = "failed"
            agent_run.outputs = {"error": str(exc)}
            agent_run.ended_at = datetime.now(UTC)
            await self.db.commit()

            return ToolExecutionResponse(
                run_id=run_id,
                tool_name=request.tool_name,
                status="failed",
                error=str(exc),
                execution_time_ms=elapsed_ms,
            )

    def _to_approval_response(self, app: Approval) -> ApprovalResponse:
        now = datetime.now(UTC)
        is_expired = app.expires_at <= now
        return ApprovalResponse(
            id=app.id,
            workspace_id=app.workspace_id,
            project_id=app.project_id,
            agent_run_id=app.agent_run_id,
            requested_by_user_id=app.requested_by_user_id,
            approved_by_user_id=app.approved_by_user_id,
            tool_name=app.tool_name,
            action_summary=app.action_summary,
            action_payload=app.action_payload,
            plan_hash=app.plan_hash,
            status=ApprovalStatus(app.status),
            decision_reason=app.decision_reason,
            expires_at=app.expires_at,
            created_at=app.created_at,
            is_expired=is_expired,
        )
