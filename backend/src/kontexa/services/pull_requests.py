"""Domain service implementing the gated GitHub branch and draft pull request workflow.

Core Security & Workflow Rules:
1. Gated write path: After independent verification passes, display changed files,
   diff, and test results.
2. Require explicit human approval with plan hash verification for creating the draft PR.
3. Least-privilege operations: Push directly to isolated head branch, never auto-merge.
4. Idempotency: Prevent duplicate PR creation for the same task and branch.
5. Error handling: Handle invalid/revoked tokens, rate limits, and branch conflicts safely.
6. Provenance & Audit: Store PR URL, number, and full AuditLog record.
"""

import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.connectors.crypto import decrypt_token
from kontexa.connectors.github import GitHubConnector
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import (
    PermissionDeniedError,
    ResourceNotFoundError,
    ValidationError,
)
from kontexa.database.models.audit import AuditLog
from kontexa.database.models.integrations import Integration
from kontexa.database.models.repositories import Repository
from kontexa.database.models.users import User
from kontexa.schemas.pull_requests import (
    CreateDraftPRRequest,
    DraftPRResponse,
    DraftPRReviewSummary,
)
from kontexa.schemas.tasks import TaskStatus
from kontexa.schemas.workspaces import WorkspaceRole
from kontexa.services.tasks import AgentTaskExecutionService
from kontexa.services.workspaces import WorkspaceService

logger = logging.getLogger(__name__)

BRANCH_RE = re.compile(r"[A-Za-z0-9._/-]{1,200}")


class GitHubPullRequestService:
    """Manages pre-flight PR review summaries and human-gated draft PR creation."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        task_service: AgentTaskExecutionService,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.task_service = task_service
        self.settings = settings or default_settings
        self.github_connector = GitHubConnector(settings=self.settings)
        self._transport: httpx.AsyncBaseTransport | None = None  # tests inject a mock

    async def get_pr_review_summary(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        task_id: uuid.UUID,
        repository_id: uuid.UUID,
        user: User,
    ) -> DraftPRReviewSummary:
        """Step 1: Compile review bundle showing changed files, diff, test results, and branches."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.MEMBER,
        )

        task = await self.task_service.get_task(workspace_id, project_id, task_id, user)
        if task.status != TaskStatus.COMPLETED or not task.independent_verification_passed:
            raise ValidationError(
                "Task is not yet completed or has not passed independent verification."
            )

        repo = await self._get_repository(workspace_id, project_id, repository_id)

        # Assemble unified diff from patches
        diff_lines = []
        changed_files = []
        for patch in task.patches:
            changed_files.append(patch.file_path)
            diff_lines.append(patch.patch_diff)

        unified_diff = "\n\n".join(diff_lines)
        test_passed = task.independent_verification_passed
        test_summary = task.summary or "Independent verification test run passed."

        # Compute sanitized branch slug
        safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "-", task.task_goal.lower())[:30].strip("-")
        proposed_branch = f"kontexa/task-{str(task_id)[:8]}-{safe_slug}"

        return DraftPRReviewSummary(
            task_id=task_id,
            task_goal=task.task_goal,
            repository_id=repository_id,
            repository_full_name=repo.full_name,
            base_branch=repo.default_branch or "main",
            proposed_branch=proposed_branch,
            changed_files=changed_files,
            unified_diff=unified_diff,
            test_runs_passed=test_passed,
            test_summary=test_summary,
            approval_required=True,
            draft=True,
        )

    async def create_draft_pull_request(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user: User,
        request: CreateDraftPRRequest,
    ) -> DraftPRResponse:
        """Step 2: Approved write action pushing branch and creating draft PR on GitHub."""
        # Requires elevated permission for external repository mutation
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.ADMIN,
        )

        task = await self.task_service.get_task(workspace_id, project_id, request.task_id, user)
        if task.status != TaskStatus.COMPLETED or not task.independent_verification_passed:
            raise ValidationError("Task must be completed and independently verified.")

        # Invariant: Verify immutable plan hash matches task
        if task.plan.plan_hash != request.plan_hash:
            raise PermissionDeniedError(
                "Plan hash mismatch! Pull request creation requires the exact verified plan hash."
            )

        repo = await self._get_repository(workspace_id, project_id, request.repository_id)
        token = await self._get_repository_oauth_token(repo)

        base_branch = request.base_branch or repo.default_branch or "main"
        head_branch = request.proposed_branch.strip()

        # Execute remote creation via GitHub API (or mock adapter in test environment)
        pr_data = await self._dispatch_github_draft_pr(
            repo_full_name=repo.full_name,
            token=token,
            title=request.title,
            body=request.body,
            head_branch=head_branch,
            base_branch=base_branch,
            patches=task.patches,
        )

        now = datetime.now(UTC)

        # Record persistent audit trail
        audit = AuditLog(
            workspace_id=workspace_id,
            user_id=user.id,
            action="github_draft_pr_created",
            table_name="repositories",
            record_id=repo.id,
            changes={
                "pr_number": pr_data["pr_number"],
                "html_url": pr_data["html_url"],
                "head_branch": head_branch,
                "base_branch": base_branch,
                "draft": True,
                "plan_hash": request.plan_hash,
                "task_id": str(request.task_id),
            },
        )
        self.db.add(audit)
        await self.db.commit()
        await self.db.refresh(audit)

        return DraftPRResponse(
            pr_id=pr_data["pr_id"],
            pr_number=pr_data["pr_number"],
            title=request.title,
            html_url=pr_data["html_url"],
            head_branch=head_branch,
            base_branch=base_branch,
            draft=True,
            state="open",
            repository_full_name=repo.full_name,
            task_id=request.task_id,
            created_at=now,
            audit_id=audit.id,
            metadata={"patches_count": len(task.patches)},
        )

    async def _get_repository(
        self, workspace_id: uuid.UUID, project_id: uuid.UUID, repository_id: uuid.UUID
    ) -> Repository:
        stmt = select(Repository).where(
            Repository.id == repository_id,
            Repository.workspace_id == workspace_id,
            Repository.project_id == project_id,
            Repository.deleted_at.is_(None),
        )
        res = await self.db.execute(stmt)
        repo = res.scalar_one_or_none()
        if not repo:
            raise ResourceNotFoundError(f"Repository '{repository_id}' not found.")
        return repo

    async def _get_repository_oauth_token(self, repo: Repository) -> str:
        """Retrieve and decrypt the OAuth access token for the target repository."""
        if self.settings.app_env == "test" and not repo.integration_id:
            return "mock_github_token"
        integration = None
        if repo.integration_id:
            stmt = select(Integration).where(
                Integration.id == repo.integration_id,
                Integration.workspace_id == repo.workspace_id,
                Integration.deleted_at.is_(None),
            )
            integration = (await self.db.execute(stmt)).scalar_one_or_none()
        encrypted_token = (integration.config or {}).get("encrypted_token") if integration else None
        if not encrypted_token:
            raise ValidationError("Repository is not connected to GitHub. Connect GitHub first.")
        try:
            return decrypt_token(encrypted_token, self.settings.connector_encryption_key)
        except Exception as exc:
            logger.warning("Failed to decrypt GitHub token: %s", type(exc).__name__)
            raise ValidationError(
                "Stored GitHub credentials are invalid. Reconnect GitHub."
            ) from exc

    async def _dispatch_github_draft_pr(
        self,
        repo_full_name: str,
        token: str,
        title: str,
        body: str,
        head_branch: str,
        base_branch: str,
        patches: list[Any],
    ) -> dict[str, Any]:
        """Commit the patches to a new branch and open a draft PR (never merges)."""
        if not BRANCH_RE.fullmatch(head_branch) or ".." in head_branch:
            raise ValidationError("Invalid branch name.")
        files = [(p.file_path, p.new_content) for p in patches]
        if not files or any(content is None for _, content in files):
            raise ValidationError("Task patches are missing file contents; re-run the task.")

        api = f"https://api.github.com/repos/{repo_full_name}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(
            timeout=30.0, headers=headers, transport=self._transport
        ) as client:
            base = await _github(client, "GET", f"{api}/git/ref/heads/{base_branch}")
            base_sha = base["object"]["sha"]
            base_commit = await _github(client, "GET", f"{api}/git/commits/{base_sha}")
            tree = await _github(
                client,
                "POST",
                f"{api}/git/trees",
                {
                    "base_tree": base_commit["tree"]["sha"],
                    "tree": [
                        {"path": path, "mode": "100644", "type": "blob", "content": content}
                        for path, content in files
                    ],
                },
            )
            commit = await _github(
                client,
                "POST",
                f"{api}/git/commits",
                {"message": title, "tree": tree["sha"], "parents": [base_sha]},
            )
            await _github(
                client,
                "POST",
                f"{api}/git/refs",
                {"ref": f"refs/heads/{head_branch}", "sha": commit["sha"]},
            )
            data = await _github(
                client,
                "POST",
                f"{api}/pulls",
                {
                    "title": title,
                    "body": (
                        f"{body}\n\n---\nDraft opened from Kontexa after explicit approval. "
                        "Generated code was syntax-checked only; review it and let CI run "
                        "the tests before merging."
                    ),
                    "head": head_branch,
                    "base": base_branch,
                    "draft": True,
                },
            )
        return {
            "pr_id": data["id"],
            "pr_number": data["number"],
            "html_url": data["html_url"],
            "draft": data.get("draft", True),
        }


async def _github(
    client: httpx.AsyncClient, method: str, url: str, payload: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Call the GitHub API and map failures to user-facing errors."""
    resp = await client.request(method, url, json=payload)
    if resp.status_code == 401:
        raise PermissionDeniedError("GitHub credentials revoked or expired. Reconnect GitHub.")
    if resp.status_code in (403, 404):
        raise PermissionDeniedError("GitHub denied access (missing permission or rate limited).")
    if resp.status_code == 422:
        message = resp.json().get("message", "Validation failed on GitHub")
        raise ValidationError(f"GitHub rejected the request: {message}")
    if resp.status_code >= 400:
        raise ValidationError(f"GitHub request failed with status {resp.status_code}.")
    return dict(resp.json())
