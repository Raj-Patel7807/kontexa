"""Unit and security sandbox policy tests for Sprint 20 Agent Task Planning and Execution."""

import json
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.ai.gateway import AIGateway
from kontexa.core.exceptions import PermissionDeniedError, ResourceNotFoundError
from kontexa.database.models.tools import AgentRun
from kontexa.database.models.users import User
from kontexa.sandbox.runner import IsolatedWorkspaceSandbox
from kontexa.schemas.code import CodeSearchResponse
from kontexa.schemas.tasks import (
    AgentTaskApproveRequest,
    AgentTaskCreateRequest,
    TaskStatus,
)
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

    async def test_sibling_directory_prefix_is_not_inside_root(self) -> None:
        """Regression: a startswith() check accepted '<root>-evil/...' as inside the root."""
        sandbox = IsolatedWorkspaceSandbox(task_id=uuid.uuid4())
        async with sandbox.create_isolated_environment() as root:
            with pytest.raises(PermissionDeniedError, match="Path traversal"):
                sandbox.write_file(f"../{root.name}-evil/x.py", "x = 1")

    async def test_syntax_checks_parse_without_executing(self, tmp_path: object) -> None:
        sandbox = IsolatedWorkspaceSandbox(task_id=uuid.uuid4())
        async with sandbox.create_isolated_environment():
            # Would create a file if executed; parsing must not run it.
            sandbox.write_file("ok.py", "open('EXECUTED', 'w')\n")
            sandbox.write_file("bad.py", "def broken(:\n")
            sandbox.write_file("bad.json", "{not json}")
            sandbox.write_file("notes.md", "# anything")

            ok = sandbox.check_syntax("ok.py")
            assert ok.passed and ok.command == "python-syntax ok.py"
            assert not (sandbox._workspace_root / "EXECUTED").exists()  # type: ignore[operator]
            bad = sandbox.check_syntax("bad.py")
            assert not bad.passed and bad.exit_code == 1 and "line 1" in bad.stderr
            assert not sandbox.check_syntax("bad.json").passed
            assert sandbox.check_syntax("notes.md").command.startswith("not-checked")


class _Store:
    """In-memory stand-in for the AgentRun table used by the service."""

    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, AgentRun] = {}

    def session(self) -> AsyncMock:
        session = AsyncMock()
        session.add = MagicMock(side_effect=self._add)
        session.get = AsyncMock(side_effect=lambda model, key: self.rows.get(key))
        empty = MagicMock()
        empty.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=empty)
        return session

    def _add(self, obj: object) -> None:
        if isinstance(obj, AgentRun):
            self.rows[obj.id] = obj


def _reply(payload: object) -> MagicMock:
    return MagicMock(content=json.dumps(payload))


PLAN = {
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
    "safety_notes": "Review before PR.",
}


class TestAgentTaskExecutionService:
    """Planning, plan-hash approval, persistence and patch generation."""

    @pytest.fixture
    def user(self) -> User:
        return User(id=uuid.uuid4(), email="dev@example.com", name="Dev", is_active=True)

    def _service(self, store: _Store, replies: list[object]) -> AgentTaskExecutionService:
        ws_service = AsyncMock(spec=WorkspaceService)
        ws_service.require_workspace_access = AsyncMock(return_value="admin")
        code_service = AsyncMock(spec=CodeSearchService)
        code_service.search_code = AsyncMock(
            return_value=CodeSearchResponse(query="task", citations=[], total_hits=0)
        )
        tool_service = AsyncMock(spec=ToolExecutionService)
        tool_service.request_approval = AsyncMock(return_value=MagicMock(id=uuid.uuid4()))
        gateway = MagicMock(spec=AIGateway)
        gateway.generate_chat = AsyncMock(side_effect=[_reply(r) for r in replies])
        return AgentTaskExecutionService(
            db=store.session(),
            ws_service=ws_service,
            code_service=code_service,
            tool_service=tool_service,
            ai_gateway=gateway,
        )

    async def _plan(self, service: AgentTaskExecutionService, user: User) -> tuple:
        ws_id, prj_id = uuid.uuid4(), uuid.uuid4()
        task = await service.plan_task(
            ws_id,
            prj_id,
            user,
            AgentTaskCreateRequest(task_goal="Add a rate limit helper", test_command="pytest"),
        )
        return ws_id, prj_id, task

    async def test_plan_is_persisted_and_hash_bound(self, user: User) -> None:
        store = _Store()
        service = self._service(store, [PLAN])
        ws_id, prj_id, task = await self._plan(service, user)

        assert task.status == TaskStatus.PLANNED
        assert len(task.plan.plan_hash) == 64
        assert store.rows[task.id].inputs["kind"] == "agent_task"

        # A fresh service instance (e.g. after a restart) still finds the task.
        reloaded = await self._service(store, []).get_task(ws_id, prj_id, task.id, user)
        assert reloaded.plan.plan_hash == task.plan.plan_hash

        with pytest.raises(PermissionDeniedError, match="Plan hash mismatch"):
            await service.approve_and_execute_task(
                ws_id, prj_id, task.id, user, AgentTaskApproveRequest(plan_hash="0" * 64)
            )

    async def test_task_is_invisible_to_other_workspaces(self, user: User) -> None:
        store = _Store()
        service = self._service(store, [PLAN])
        _, prj_id, task = await self._plan(service, user)
        with pytest.raises(ResourceNotFoundError):
            await service.get_task(uuid.uuid4(), prj_id, task.id, user)

    async def test_approved_task_produces_checked_patch_after_repair(self, user: User) -> None:
        store = _Store()
        broken = {"files": [{"path": "src/feature.py", "content": "def limit(:\n"}]}
        fixed = {"files": [{"path": "src/feature.py", "content": "def limit():\n    return 1\n"}]}
        service = self._service(store, [PLAN, broken, fixed])
        ws_id, prj_id, task = await self._plan(service, user)

        res = await service.approve_and_execute_task(
            ws_id, prj_id, task.id, user, AgentTaskApproveRequest(plan_hash=task.plan.plan_hash)
        )

        assert res.status == TaskStatus.COMPLETED
        assert res.repair_attempts_used == 1
        assert [t.passed for t in res.test_runs] == [False, True]
        assert res.patches[0].file_path == "src/feature.py"
        assert "+def limit():" in res.patches[0].patch_diff
        assert res.patches[0].new_content == "def limit():\n    return 1\n"
        assert "was not run" in (res.summary or "")
        assert res.is_ready_for_pr is True

        with pytest.raises(PermissionDeniedError, match="already approved"):
            await service.approve_and_execute_task(
                ws_id, prj_id, task.id, user, AgentTaskApproveRequest(plan_hash=task.plan.plan_hash)
            )

    async def test_unplanned_file_or_bad_output_fails_closed(self, user: User) -> None:
        store = _Store()
        sneaky = {"files": [{"path": ".github/workflows/ci.yml", "content": "pwned"}]}
        service = self._service(store, [PLAN, sneaky])
        ws_id, prj_id, task = await self._plan(service, user)

        res = await service.approve_and_execute_task(
            ws_id, prj_id, task.id, user, AgentTaskApproveRequest(plan_hash=task.plan.plan_hash)
        )
        assert res.status == TaskStatus.FAILED
        assert res.patches == []
        assert res.is_ready_for_pr is False
        assert "unplanned files" in (res.summary or "")
