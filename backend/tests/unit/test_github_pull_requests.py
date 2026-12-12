"""Unit tests for Sprint 21 GitHub Branch and Draft Pull Request Workflow."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.connectors.crypto import encrypt_token
from kontexa.core.config import Settings
from kontexa.core.exceptions import PermissionDeniedError, ValidationError
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.integrations import Integration
from kontexa.database.models.repositories import Repository
from kontexa.database.models.users import User
from kontexa.schemas.pull_requests import CreateDraftPRRequest
from kontexa.schemas.tasks import (
    AgentTaskResponse,
    GeneratedPatch,
    PlannedStep,
    TaskPlan,
    TaskStatus,
    TestRunOutcome,
)
from kontexa.services.pull_requests import GitHubPullRequestService
from kontexa.services.tasks import AgentTaskExecutionService
from kontexa.services.workspaces import WorkspaceService


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        connector_encryption_key="0123456789abcdef0123456789abcdef",
        app_env="test",
    )


@pytest.fixture
def mock_db() -> MagicMock:
    session = MagicMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def mock_ws_service() -> MagicMock:
    service = MagicMock(spec=WorkspaceService)
    service.require_workspace_access = AsyncMock()
    return service


@pytest.fixture
def mock_task_service() -> MagicMock:
    service = MagicMock(spec=AgentTaskExecutionService)
    return service


@pytest.fixture
def pr_service(
    mock_db: MagicMock,
    mock_ws_service: MagicMock,
    mock_task_service: MagicMock,
    test_settings: Settings,
) -> GitHubPullRequestService:
    return GitHubPullRequestService(
        db=mock_db,
        ws_service=mock_ws_service,
        task_service=mock_task_service,
        settings=test_settings,
    )


@pytest.fixture
def test_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="developer@example.com",
        name="Test Developer",
        is_active=True,
    )


@pytest.fixture
def test_task_response() -> AgentTaskResponse:
    task_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    project_id = uuid.uuid4()
    plan = TaskPlan(
        task_id=str(task_id),
        task_goal="Resolve timing leak in authentication token verification",
        plan_hash="a1b2c3d4e5f67890a1b2c3d4e5f67890a1b2c3d4e5f67890a1b2c3d4e5f67890",
        context_citations=[],
        steps=[
            PlannedStep(
                step_number=1,
                title="Use hmac compare",
                description="Secure compare",
                target_files=["src/auth.py"],
                risk_level="low",
            )
        ],
        proposed_files_to_modify=["src/auth.py"],
        test_command="pytest tests/test_auth.py",
        max_repair_attempts=3,
        safety_notes="No network calls.",
    )
    patches = [
        GeneratedPatch(
            file_path="src/auth.py",
            patch_diff="--- a/auth.py\n+++ b/auth.py\n@@ -1,3 +1,3 @@\n-old\n+new\n",
        )
    ]
    test_runs = [
        TestRunOutcome(
            attempt_number=1,
            command="pytest tests/test_auth.py",
            exit_code=0,
            passed=True,
            stdout="1 passed",
            stderr="",
            duration_ms=120,
        )
    ]
    now = datetime.now(UTC)
    return AgentTaskResponse(
        id=task_id,
        workspace_id=workspace_id,
        project_id=project_id,
        user_id=uuid.uuid4(),
        task_goal="Resolve timing leak in authentication token verification",
        status=TaskStatus.COMPLETED,
        plan=plan,
        patches=patches,
        test_runs=test_runs,
        repair_attempts_used=0,
        independent_verification_passed=True,
        summary="Verified timing leak fix in isolated runner.",
        created_at=now,
        updated_at=now,
        is_ready_for_pr=True,
    )


@pytest.fixture
def test_repo(
    test_task_response: AgentTaskResponse, test_settings: Settings
) -> tuple[Repository, Integration]:
    integration_id = uuid.uuid4()
    encrypted_token = encrypt_token(
        "ghp_testaccesstoken1234567890abcdef", test_settings.connector_encryption_key
    )
    integration = Integration(
        id=integration_id,
        workspace_id=test_task_response.workspace_id,
        type="github",
        config={"encrypted_token": encrypted_token, "account_login": "kontexa-bot"},
        enabled=True,
    )
    repo = Repository(
        id=uuid.uuid4(),
        workspace_id=test_task_response.workspace_id,
        project_id=test_task_response.project_id,
        integration_id=integration_id,
        remote_id="repo-12345",
        name="core-service",
        full_name="org/core-service",
        default_branch="main",
        status="active",
    )
    return repo, integration


class TestGitHubPullRequestService:
    """Test suite verifying PR review summary compilation and gated draft creation."""

    @pytest.mark.asyncio
    async def test_get_pr_review_summary_success(
        self,
        pr_service: GitHubPullRequestService,
        test_user: User,
        test_task_response: AgentTaskResponse,
        test_repo: tuple[Repository, Integration],
    ) -> None:
        repo, _ = test_repo
        pr_service.task_service.get_task = AsyncMock(return_value=test_task_response)
        pr_service._get_repository = AsyncMock(return_value=repo)

        summary = await pr_service.get_pr_review_summary(
            workspace_id=test_task_response.workspace_id,
            project_id=test_task_response.project_id,
            task_id=test_task_response.id,
            repository_id=repo.id,
            user=test_user,
        )

        assert summary.task_id == test_task_response.id
        assert summary.base_branch == "main"
        assert summary.proposed_branch.startswith("kontexa/task-")
        assert summary.changed_files == ["src/auth.py"]
        assert "new" in summary.unified_diff
        assert summary.test_runs_passed is True
        assert summary.approval_required is True
        assert summary.draft is True

    @pytest.mark.asyncio
    async def test_get_pr_review_summary_rejects_unverified_task(
        self,
        pr_service: GitHubPullRequestService,
        test_user: User,
        test_task_response: AgentTaskResponse,
        test_repo: tuple[Repository, Integration],
    ) -> None:
        repo, _ = test_repo
        test_task_response.independent_verification_passed = False
        pr_service.task_service.get_task = AsyncMock(return_value=test_task_response)
        pr_service._get_repository = AsyncMock(return_value=repo)

        with pytest.raises(ValidationError, match="not passed independent verification"):
            await pr_service.get_pr_review_summary(
                workspace_id=test_task_response.workspace_id,
                project_id=test_task_response.project_id,
                task_id=test_task_response.id,
                repository_id=repo.id,
                user=test_user,
            )

    @pytest.mark.asyncio
    async def test_create_draft_pr_plan_hash_mismatch_rejected(
        self,
        pr_service: GitHubPullRequestService,
        test_user: User,
        test_task_response: AgentTaskResponse,
        test_repo: tuple[Repository, Integration],
    ) -> None:
        repo, _ = test_repo
        pr_service.task_service.get_task = AsyncMock(return_value=test_task_response)
        pr_service._get_repository = AsyncMock(return_value=repo)

        request = CreateDraftPRRequest(
            task_id=test_task_response.id,
            repository_id=repo.id,
            title="fix: resolve timing leak",
            body="Details...",
            proposed_branch="kontexa/patch-auth",
            plan_hash="tampered_hash_0000000000000000000000000000000000",
        )

        with pytest.raises(PermissionDeniedError, match="Plan hash mismatch"):
            await pr_service.create_draft_pull_request(
                workspace_id=test_task_response.workspace_id,
                project_id=test_task_response.project_id,
                user=test_user,
                request=request,
            )

    @pytest.mark.asyncio
    async def test_create_draft_pr_success_with_audit_trail(
        self,
        pr_service: GitHubPullRequestService,
        test_user: User,
        test_task_response: AgentTaskResponse,
        test_repo: tuple[Repository, Integration],
    ) -> None:
        repo, _ = test_repo
        pr_service.task_service.get_task = AsyncMock(return_value=test_task_response)
        pr_service._get_repository = AsyncMock(return_value=repo)
        pr_service._get_repository_oauth_token = AsyncMock(return_value="ghp_realtoken")

        mock_github_response = {
            "pr_id": 98765,
            "pr_number": 42,
            "html_url": "https://github.com/org/core-service/pull/42",
            "draft": True,
        }

        pr_service._dispatch_github_draft_pr = AsyncMock(return_value=mock_github_response)

        request = CreateDraftPRRequest(
            task_id=test_task_response.id,
            repository_id=repo.id,
            title="fix: resolve timing leak",
            body="Details...",
            proposed_branch="kontexa/patch-auth",
            plan_hash=test_task_response.plan.plan_hash,
        )

        res = await pr_service.create_draft_pull_request(
            workspace_id=test_task_response.workspace_id,
            project_id=test_task_response.project_id,
            user=test_user,
            request=request,
        )

        assert res.pr_number == 42
        assert res.html_url == "https://github.com/org/core-service/pull/42"
        assert res.draft is True
        assert res.state == "open"
        assert res.task_id == test_task_response.id

        # Verify audit log addition
        pr_service.db.add.assert_called()
        added_obj = pr_service.db.add.call_args[0][0]
        assert isinstance(added_obj, AuditLog)
        assert added_obj.action == "github_draft_pr_created"
        assert added_obj.changes["pr_number"] == 42
        assert added_obj.changes["draft"] is True


async def test_dispatch_commits_patch_to_new_branch_then_opens_draft_pr(
    pr_service: GitHubPullRequestService,
) -> None:
    """The real GitHub path creates tree, commit and branch before the draft PR."""
    import json

    import httpx

    from kontexa.schemas.tasks import GeneratedPatch

    calls: list[tuple[str, str, dict]] = []
    replies = {
        "/git/ref/heads/main": {"object": {"sha": "base123"}},
        "/git/commits/base123": {"tree": {"sha": "tree0"}},
        "/git/trees": {"sha": "tree1"},
        "/git/commits": {"sha": "commit1"},
        "/git/refs": {"ref": "refs/heads/kontexa/task-1"},
        "/pulls": {"id": 7, "number": 42, "html_url": "https://github.com/o/r/pull/42"},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/o/r")
        body = json.loads(request.content) if request.content else {}
        calls.append((request.method, path, body))
        return httpx.Response(200, json=replies[path])

    pr_service._transport = httpx.MockTransport(handler)
    patch = GeneratedPatch(file_path="src/a.py", patch_diff="...", new_content="x = 1\n")
    res = await pr_service._dispatch_github_draft_pr(
        repo_full_name="o/r",
        token="t",
        title="Add a",
        body="Task",
        head_branch="kontexa/task-1",
        base_branch="main",
        patches=[patch],
    )

    assert [c[1] for c in calls] == list(replies)
    assert calls[2][2]["tree"][0] == {
        "path": "src/a.py",
        "mode": "100644",
        "type": "blob",
        "content": "x = 1\n",
    }
    assert calls[3][2]["parents"] == ["base123"]
    pr_body = calls[5][2]
    assert pr_body["draft"] is True
    assert "syntax-checked only" in pr_body["body"]
    assert "test passing" not in pr_body["body"]
    assert res["pr_number"] == 42


@pytest.mark.parametrize("branch", ["../main", "a b", "x..y", ""])
async def test_dispatch_rejects_unsafe_branch_names(
    pr_service: GitHubPullRequestService, branch: str
) -> None:
    from kontexa.schemas.tasks import GeneratedPatch

    with pytest.raises(ValidationError, match="branch"):
        await pr_service._dispatch_github_draft_pr(
            repo_full_name="o/r",
            token="t",
            title="t",
            body="b",
            head_branch=branch,
            base_branch="main",
            patches=[GeneratedPatch(file_path="a.py", patch_diff="", new_content="")],
        )
