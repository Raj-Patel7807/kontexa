"""Unit and security sandbox policy tests for Sprint 20 Agent Task Planning and Execution."""

import json
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.ai.gateway import AIGateway
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.core.config import Settings
from kontexa.core.exceptions import PermissionDeniedError
from kontexa.database.models.users import User
from kontexa.sandbox.runner import IsolatedWorkspaceSandbox
from kontexa.schemas.code import CodeSearchResponse
from kontexa.schemas.tasks import (
    AgentTaskApproveRequest,
    AgentTaskCreateRequest,
    TaskStatus,
)
from kontexa.schemas.tools import ApprovalResponse, ApprovalStatus
from kontexa.services.code import CodeSearchService
from kontexa.services.tasks import AgentTaskExecutionService
from kontexa.services.tools import ToolExecutionService
from kontexa.services.workspaces import WorkspaceService


class TestIsolatedWorkspaceSandbox:
    """Test path traversal guards, security boundaries, and command blocking."""

    @pytest.mark.asyncio
    async def test_path_traversal_escapes_rejected(self) -> None:
        task_id = uuid.uuid4()
        sandbox = IsolatedWorkspaceSandbox(task_id=task_id)

        async with sandbox.create_isolated_environment():
            # Attempt directory traversal out of sandbox root
            with pytest.raises(PermissionDeniedError, match="Path traversal detected"):
                sandbox.write_file("../../etc/shadow", "malicious_content")

    @pytest.mark.asyncio
    async def test_blocked_sensitive_files_rejected(self) -> None:
        task_id = uuid.uuid4()
        sandbox = IsolatedWorkspaceSandbox(task_id=task_id)

        async with sandbox.create_isolated_environment():
            # Attempt to touch .env file
            with pytest.raises(PermissionDeniedError, match="restricted pattern"):
                sandbox.write_file(".env", "DATABASE_URL=secret")

            # Attempt to touch id_rsa
            with pytest.raises(PermissionDeniedError, match="restricted pattern"):
                sandbox.write_file("id_rsa", "PRIVATE KEY")

    @pytest.mark.asyncio
    async def test_dangerous_shell_command_blocked(self) -> None:
        task_id = uuid.uuid4()
        sandbox = IsolatedWorkspaceSandbox(task_id=task_id)

        async with sandbox.create_isolated_environment():
            outcome = await sandbox.execute_test_command("sudo rm -rf /")
            assert outcome.passed is False
            assert outcome.exit_code == 126
            assert "Security Policy Violation" in outcome.stderr


class TestAgentTaskExecutionService:
    """Test full planning, approval hash verification, and isolated execution."""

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
        service.require_workspace_access = AsyncMock(return_value="admin")
        return service

    @pytest.fixture
    def mock_code_service(self) -> AsyncMock:
        service = AsyncMock(spec=CodeSearchService)
        service.search_code = AsyncMock(
            return_value=CodeSearchResponse(query="task", citations=[], total_hits=0)
        )
        return service

    @pytest.fixture
    def mock_tool_service(self) -> AsyncMock:
        service = AsyncMock(spec=ToolExecutionService)
        service.request_approval = AsyncMock(
            return_value=ApprovalResponse(
                id=uuid.uuid4(),
                workspace_id=uuid.uuid4(),
                project_id=uuid.uuid4(),
                tool_name="agent_development_task",
                action_summary="Execute task",
                action_payload={},
                plan_hash="mock-hash",
                status=ApprovalStatus.APPROVED,
                expires_at=pytest.importorskip("datetime").datetime.now(
                    pytest.importorskip("datetime").UTC
                ),
                created_at=pytest.importorskip("datetime").datetime.now(
                    pytest.importorskip("datetime").UTC
                ),
                is_expired=False,
            )
        )
        return service

    @pytest.fixture
    def ai_gateway(self) -> AIGateway:
        settings = Settings()
        gateway = AIGateway(settings=settings)
        mock_provider = MockAIProvider()
        mock_plan = {
            "steps": [
                {
                    "step_number": 1,
                    "title": "Add helper function",
                    "description": "Implement feature",
                    "target_files": ["src/feature.py"],
                    "risk_level": "low",
                }
            ],
            "proposed_files_to_modify": ["src/feature.py"],
            "test_command": "pytest tests/",
            "safety_notes": "Isolated execution enforced.",
        }
        mock_provider.set_canned_response(json.dumps(mock_plan))
        gateway._providers["mock"] = mock_provider
        gateway._default_provider_name = "mock"
        return gateway

    @pytest.mark.asyncio
    async def test_task_planning_and_approval_binding(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
        mock_tool_service: AsyncMock,
        ai_gateway: AIGateway,
    ) -> None:
        service = AgentTaskExecutionService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            tool_service=mock_tool_service,
            ai_gateway=ai_gateway,
        )

        ws_id = uuid.uuid4()
        prj_id = uuid.uuid4()
        user = User(
            id=uuid.uuid4(),
            email="developer@kontexa.ai",
            name="Developer",
            is_active=True,
        )

        # 1. Plan task
        plan_req = AgentTaskCreateRequest(
            task_goal="Implement rate limiting helper",
            relevant_files=["src/feature.py"],
            test_command="pytest tests/",
        )

        task_res = await service.plan_task(ws_id, prj_id, user, plan_req)

        assert task_res.status == TaskStatus.PLANNED
        assert len(task_res.plan.steps) == 1
        assert task_res.plan.plan_hash is not None
        assert len(task_res.plan.plan_hash) == 64

        # 2. Approve with altered plan hash -> MUST BE REJECTED
        with pytest.raises(PermissionDeniedError, match="Plan hash mismatch"):
            await service.approve_and_execute_task(
                workspace_id=ws_id,
                project_id=prj_id,
                task_id=task_res.id,
                user=user,
                approval_req=AgentTaskApproveRequest(
                    plan_hash="invalid-tampered-hash-0000000000000000000000000000000000000000",
                ),
            )

        # 3. Approve with exact computed plan hash -> MUST EXECUTE
        exec_res = await service.approve_and_execute_task(
            workspace_id=ws_id,
            project_id=prj_id,
            task_id=task_res.id,
            user=user,
            approval_req=AgentTaskApproveRequest(
                plan_hash=task_res.plan.plan_hash,
            ),
        )

        assert exec_res.status == TaskStatus.COMPLETED
        assert exec_res.independent_verification_passed is True
        assert len(exec_res.patches) == 1
        assert exec_res.patches[0].file_path == "src/feature.py"
        assert exec_res.is_ready_for_pr is True
