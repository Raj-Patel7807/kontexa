"""Unit and policy tests for Sprint 19 Tool Registry, Risk Tiers, and Human Approvals."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.core.exceptions import PermissionDeniedError
from kontexa.database.models.approvals import Approval
from kontexa.database.models.users import User
from kontexa.schemas.tools import (
    ApprovalStatus,
    ToolActionType,
    ToolDefinition,
    ToolExecutionRequest,
    ToolRiskTier,
)
from kontexa.services.tools import ToolExecutionService
from kontexa.services.workspaces import WorkspaceService
from kontexa.tools.hashing import compute_plan_hash
from kontexa.tools.registry import ToolRegistry


class TestPlanHashing:
    """Test cryptographic plan hash invariants."""

    def test_plan_hash_determinism_and_whitespace_invariance(self) -> None:
        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        tool = "create_draft_pull_request"

        payload_1 = {"title": "Add feature", "branch_name": "feat/xyz", "draft": True}
        # Different key ordering
        payload_2 = {"draft": True, "branch_name": "feat/xyz", "title": "Add feature"}

        hash_1 = compute_plan_hash(ws_id, prj_id, tool, payload_1)
        hash_2 = compute_plan_hash(ws_id, prj_id, tool, payload_2)

        assert hash_1 == hash_2
        assert len(hash_1) == 64

    def test_plan_hash_changes_on_argument_modification(self) -> None:
        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        tool = "apply_file_patch"

        payload_1 = {"file_path": "src/main.py", "patch_content": "+def foo(): pass"}
        payload_2 = {"file_path": "src/main.py", "patch_content": "+def foo(): return 1"}

        hash_1 = compute_plan_hash(ws_id, prj_id, tool, payload_1)
        hash_2 = compute_plan_hash(ws_id, prj_id, tool, payload_2)

        assert hash_1 != hash_2


class TestToolRegistryAndExecutionPolicy:
    """Test tool execution policies, write blocking, and approval verification."""

    @pytest.fixture
    def mock_db_session(self) -> AsyncMock:
        session = AsyncMock()
        session.add = MagicMock()
        session.commit = AsyncMock()
        session.refresh = AsyncMock()
        return session

    @pytest.fixture
    def mock_ws_service(self) -> AsyncMock:
        service = AsyncMock(spec=WorkspaceService)
        service.require_workspace_access = AsyncMock(return_value="owner")
        return service

    @pytest.fixture
    def custom_registry(self) -> ToolRegistry:
        reg = ToolRegistry()

        # Register a test-specific write tool
        write_tool = ToolDefinition(
            name="write_test_action",
            description="Mutating test tool",
            action_type=ToolActionType.WRITE,
            risk_tier=ToolRiskTier.WRITE_APPROVAL_REQUIRED,
            timeout_seconds=5,
            requires_approval=True,
            parameters_schema={"type": "object"},
        )

        async def _handler(arguments: dict, context: dict) -> dict:
            return {"status": "executed", "arguments": arguments}

        reg.register(write_tool, _handler)
        return reg

    @pytest.mark.asyncio
    async def test_read_only_tool_executes_without_approval(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
    ) -> None:
        service = ToolExecutionService(
            db=mock_db_session,
            ws_service=mock_ws_service,
        )

        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        user = User(
            id=uuid.uuid4(),
            email="dev@kontexa.ai",
            name="Developer",
            is_active=True,
        )

        req = ToolExecutionRequest(
            tool_name="repository_tree_lookup",
            arguments={"path_prefix": "src"},
        )

        res = await service.execute_tool(ws_id, prj_id, user, req)

        assert res.status == "completed"
        assert res.requires_approval is False
        assert res.output["file_count"] == 42

    @pytest.mark.asyncio
    async def test_write_tool_without_approval_is_blocked(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        custom_registry: ToolRegistry,
    ) -> None:
        service = ToolExecutionService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            registry=custom_registry,
        )

        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        user = User(
            id=uuid.uuid4(),
            email="dev@kontexa.ai",
            name="Developer",
            is_active=True,
        )

        # Attempt to run write tool without approval_id
        req = ToolExecutionRequest(
            tool_name="write_test_action",
            arguments={"key": "val"},
        )

        res = await service.execute_tool(ws_id, prj_id, user, req)

        assert res.status == "approval_required"
        assert res.requires_approval is True
        assert res.plan_hash is not None
        assert "requires prior human approval" in res.error

    @pytest.mark.asyncio
    async def test_write_tool_with_valid_approval_executes_successfully(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        custom_registry: ToolRegistry,
    ) -> None:
        service = ToolExecutionService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            registry=custom_registry,
        )

        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        user = User(
            id=uuid.uuid4(),
            email="dev@kontexa.ai",
            name="Developer",
            is_active=True,
        )

        args = {"title": "Update config", "path": "cfg.json"}
        plan_hash = compute_plan_hash(ws_id, prj_id, "write_test_action", args)

        app_id = uuid.uuid4()
        valid_approval = Approval(
            id=app_id,
            workspace_id=ws_id,
            project_id=prj_id,
            tool_name="write_test_action",
            action_summary="Update config",
            action_payload=args,
            plan_hash=plan_hash,
            status=ApprovalStatus.APPROVED,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

        # Mock DB select returning valid_approval
        mock_exec_result = MagicMock()
        mock_exec_result.scalar_one_or_none.return_value = valid_approval
        mock_db_session.execute = AsyncMock(return_value=mock_exec_result)

        req = ToolExecutionRequest(
            tool_name="write_test_action",
            arguments=args,
            approval_id=app_id,
        )

        res = await service.execute_tool(ws_id, prj_id, user, req)

        assert res.status == "completed"
        assert res.output["status"] == "executed"

    @pytest.mark.asyncio
    async def test_write_tool_with_modified_arguments_rejected(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        custom_registry: ToolRegistry,
    ) -> None:
        service = ToolExecutionService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            registry=custom_registry,
        )

        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        user = User(
            id=uuid.uuid4(),
            email="dev@kontexa.ai",
            name="Developer",
            is_active=True,
        )

        approved_args = {"title": "Safe Title"}
        plan_hash = compute_plan_hash(ws_id, prj_id, "write_test_action", approved_args)

        app_id = uuid.uuid4()
        valid_approval = Approval(
            id=app_id,
            workspace_id=ws_id,
            project_id=prj_id,
            tool_name="write_test_action",
            action_summary="Safe action",
            action_payload=approved_args,
            plan_hash=plan_hash,
            status=ApprovalStatus.APPROVED,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

        mock_exec_result = MagicMock()
        mock_exec_result.scalar_one_or_none.return_value = valid_approval
        mock_db_session.execute = AsyncMock(return_value=mock_exec_result)

        # Tampered argument payload!
        tampered_args = {"title": "Malicious Tampered Title"}
        req = ToolExecutionRequest(
            tool_name="write_test_action",
            arguments=tampered_args,
            approval_id=app_id,
        )

        with pytest.raises(PermissionDeniedError, match="arguments do not match the approved plan"):
            await service.execute_tool(ws_id, prj_id, user, req)

    @pytest.mark.asyncio
    async def test_expired_approval_rejected(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        custom_registry: ToolRegistry,
    ) -> None:
        service = ToolExecutionService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            registry=custom_registry,
        )

        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        user = User(
            id=uuid.uuid4(),
            email="dev@kontexa.ai",
            name="Developer",
            is_active=True,
        )

        args = {"title": "Update config"}
        plan_hash = compute_plan_hash(ws_id, prj_id, "write_test_action", args)

        app_id = uuid.uuid4()
        # Expired 10 minutes ago
        expired_approval = Approval(
            id=app_id,
            workspace_id=ws_id,
            project_id=prj_id,
            tool_name="write_test_action",
            action_summary="Update config",
            action_payload=args,
            plan_hash=plan_hash,
            status=ApprovalStatus.APPROVED,
            expires_at=datetime.now(UTC) - timedelta(minutes=10),
        )

        mock_exec_result = MagicMock()
        mock_exec_result.scalar_one_or_none.return_value = expired_approval
        mock_db_session.execute = AsyncMock(return_value=mock_exec_result)

        req = ToolExecutionRequest(
            tool_name="write_test_action",
            arguments=args,
            approval_id=app_id,
        )

        with pytest.raises(PermissionDeniedError, match="Approval has expired"):
            await service.execute_tool(ws_id, prj_id, user, req)
