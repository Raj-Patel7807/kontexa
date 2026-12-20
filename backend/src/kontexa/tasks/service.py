"""Create tasks, record human decisions and run the background phases."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.core.config import Settings
from kontexa.core.exceptions import ConflictError, ResourceNotFoundError, ValidationError
from kontexa.database.models import (
    AnalysisFinding,
    AuditLog,
    Repository,
    Task,
    TaskApproval,
    TaskExecution,
    TaskPlan,
)
from kontexa.github.connection import GitHubConnectionService
from kontexa.repositories.git import checkout
from kontexa.tasks.executor import ExecutionError, PlanExecutor
from kontexa.tasks.planner import create_plan
from kontexa.tasks.publisher import publish
from kontexa.tasks.schemas import Plan
from kontexa.tasks.state import TaskStatus, task_event, transition
from kontexa.worker.queue import enqueue

logger = logging.getLogger(__name__)


class TaskCancelledError(Exception):
    """The user cancelled the task while a worker was busy with it."""


class TaskService:
    """Everything a person can do with a task."""

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def create(
        self,
        repo: Repository,
        user_id: uuid.UUID,
        *,
        title: str = "",
        description: str = "",
        issue_number: int | None = None,
        finding_id: uuid.UUID | None = None,
    ) -> Task:
        """Create a task from a description, a GitHub issue or an analysis finding."""
        if repo.indexed_commit is None:
            raise ConflictError("Wait until the repository has been indexed.")
        source = "prompt"
        if issue_number is not None:
            source = "issue"
            github = await GitHubConnectionService(self.db, self.settings).client(repo.workspace_id)
            issue = await github.get_issue(repo.full_name, issue_number)
            title = title or issue["title"]
            description = f"{issue.get('body') or ''}\n\n{description}".strip() or title
        elif finding_id is not None:
            source = "finding"
            finding = await self.db.get(AnalysisFinding, finding_id)
            if finding is None or finding.repository_id != repo.id:
                raise ResourceNotFoundError("Finding not found.")
            title = title or f"Fix: {finding.title}"
            description = (
                f"{finding.path} lines {finding.start_line}-{finding.end_line}\n\n"
                f"{finding.description}\n\nSuggested fix: {finding.suggestion or 'none'}"
                f"\n\n{description}"
            ).strip()
        if not title.strip() or not description.strip():
            raise ValidationError("Describe what should be done.")
        task = Task(
            id=uuid.uuid4(),
            workspace_id=repo.workspace_id,
            repository_id=repo.id,
            created_by=user_id,
            title=title.strip()[:300],
            description=description[:20_000],
            source=source,
            issue_number=issue_number,
            finding_id=finding_id,
            status=TaskStatus.PLANNING.value,
        )
        self.db.add(task)
        await self.db.flush()
        task_event(self.db, task, "Task created", type="task.status")
        await self._enqueue(task, "task.plan")
        return task

    async def get(self, workspace_id: uuid.UUID, task_id: uuid.UUID) -> Task:
        task = await self.db.get(Task, task_id)
        if task is None or task.workspace_id != workspace_id:
            raise ResourceNotFoundError("Task not found.")
        return task

    async def latest_plan(self, task_id: uuid.UUID) -> TaskPlan | None:
        stmt = (
            select(TaskPlan)
            .where(TaskPlan.task_id == task_id)
            .order_by(TaskPlan.version.desc())
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def latest_execution(self, task_id: uuid.UUID) -> TaskExecution | None:
        stmt = (
            select(TaskExecution)
            .where(TaskExecution.task_id == task_id)
            .order_by(TaskExecution.number.desc())
            .limit(1)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def approve_plan(self, task: Task, user_id: uuid.UUID, plan_hash: str) -> None:
        """Approve exactly the plan version that was shown, and start the execution."""
        plan = await self.latest_plan(task.id)
        if plan is None or plan.plan_hash != plan_hash:
            raise ConflictError("The plan has changed. Review the current version.")
        await transition(self.db, task, TaskStatus.EXECUTING, f"Plan {plan.version} approved")
        self._decide(task, user_id, "plan", "approved", plan_hash)
        await self._enqueue(task, "task.execute", plan_id=str(plan.id))

    async def request_changes(self, task: Task, user_id: uuid.UUID, feedback: str) -> None:
        """Reject the plan (or the finished patch) and plan again with the feedback."""
        plan = await self.latest_plan(task.id)
        if plan is None:
            raise ConflictError("There is no plan yet.")
        await transition(self.db, task, TaskStatus.PLANNING, "Changes requested")
        plan.feedback = feedback
        self._decide(task, user_id, "plan", "rejected", plan.plan_hash, feedback)
        await self._enqueue(task, "task.plan")

    async def retry(self, task: Task) -> None:
        """Repeat the failed phase: the execution if its plan was approved, else the planning."""
        plan = await self.latest_plan(task.id)
        approved = plan is not None and await self._is_approved(task.id, "plan", plan.plan_hash)
        if plan is not None and approved and task.status != TaskStatus.CANCELLED:
            await transition(self.db, task, TaskStatus.EXECUTING, "Execution restarted")
            await self._enqueue(task, "task.execute", plan_id=str(plan.id))
        else:
            await transition(self.db, task, TaskStatus.PLANNING, "Planning restarted")
            await self._enqueue(task, "task.plan")

    async def cancel(self, task: Task) -> None:
        """Stop the task. A running worker notices at its next progress report."""
        await transition(self.db, task, TaskStatus.CANCELLED, "Task cancelled")

    async def approve_publish(self, task: Task, user_id: uuid.UUID, patch_hash: str) -> None:
        """Allow publishing exactly the patch that was shown."""
        execution = await self.latest_execution(task.id)
        if execution is None or execution.patch_hash != patch_hash:
            raise ConflictError("The patch has changed. Review the current version.")
        await GitHubConnectionService(self.db, self.settings).require_client(task.workspace_id)
        await transition(self.db, task, TaskStatus.PUBLISHING, "Publishing approved")
        self._decide(task, user_id, "publish", "approved", patch_hash)
        await self._enqueue(task, "task.publish", execution_id=str(execution.id))

    async def _is_approved(self, task_id: uuid.UUID, action: str, subject: str) -> bool:
        stmt = select(TaskApproval.id).where(
            TaskApproval.task_id == task_id,
            TaskApproval.action == action,
            TaskApproval.decision == "approved",
            TaskApproval.subject_hash == subject,
        )
        return (await self.db.execute(stmt.limit(1))).first() is not None

    def _decide(
        self,
        task: Task,
        user_id: uuid.UUID,
        action: str,
        decision: str,
        subject: str,
        comment: str | None = None,
    ) -> None:
        self.db.add(
            TaskApproval(
                task_id=task.id,
                user_id=user_id,
                action=action,
                decision=decision,
                subject_hash=subject,
                comment=comment,
            )
        )
        self.db.add(
            AuditLog(
                workspace_id=task.workspace_id,
                user_id=user_id,
                action=f"task.{action}_{decision}",
                table_name="tasks",
                record_id=task.id,
                changes={"hash": subject},
            )
        )

    async def _enqueue(self, task: Task, kind: str, **payload: str) -> None:
        await enqueue(
            self.db,
            workspace_id=task.workspace_id,
            kind=kind,
            payload={"task_id": str(task.id), **payload},
            dedupe_key=f"{kind}:{task.id}",
        )


class TaskRunner:
    """Worker side: planning, execution and publishing."""

    def __init__(self, db: AsyncSession, settings: Settings, gateway: AIGateway) -> None:
        self.db = db
        self.settings = settings
        self.gateway = gateway
        self.service = TaskService(db, settings)

    async def _load(self, task_id: uuid.UUID, expected: TaskStatus) -> tuple[Task, Repository]:
        task = await self.db.get(Task, task_id)
        if task is None or task.status != expected.value:
            raise TaskCancelledError
        return task, await self.db.get_one(Repository, task.repository_id)

    async def _report(self, task: Task, expected: TaskStatus, message: str) -> None:
        """Store progress and stop if the user cancelled in the meantime."""
        task_event(self.db, task, message)
        await self.db.commit()
        await self.db.refresh(task)
        if task.status != expected.value:
            raise TaskCancelledError

    async def plan(self, task_id: uuid.UUID) -> None:
        """Create the next plan version and wait for a decision."""
        task, repo = await self._load(task_id, TaskStatus.PLANNING)
        if repo.indexed_commit is None:
            raise ValidationError("The repository has no index yet.")
        previous = await self.service.latest_plan(task.id)

        async def on_step(message: str) -> None:
            await self._report(task, TaskStatus.PLANNING, message)

        await on_step("Exploring the code")
        base_commit = repo.indexed_commit
        plan = await create_plan(self.db, self.gateway, task, repo, previous, on_step)
        version = (previous.version if previous else 0) + 1
        self.db.add(
            TaskPlan(
                task_id=task.id,
                version=version,
                plan_hash=plan.digest(base_commit),
                base_commit=base_commit,
                content=plan.model_dump(),
            )
        )
        await transition(
            self.db, task, TaskStatus.PLAN_REVIEW, f"Plan {version} is ready for review"
        )
        await self.db.commit()

    async def execute(self, task_id: uuid.UUID, plan_id: uuid.UUID) -> None:
        """Run the approved plan and store the patch."""
        task, repo = await self._load(task_id, TaskStatus.EXECUTING)
        stored = await self.db.get_one(TaskPlan, plan_id)
        plan = Plan(**stored.content)
        # Approval covers the hash, so the content must still produce it.
        digest = plan.digest(stored.base_commit)
        if digest != stored.plan_hash or not await self.service._is_approved(
            task.id, "plan", digest
        ):
            raise ValidationError("The plan is not approved.")
        await self.db.execute(
            update(TaskExecution)
            .where(TaskExecution.task_id == task.id, TaskExecution.status == "running")
            .values(status="failed", error="The worker stopped before it finished.")
        )
        count = select(func.count()).where(TaskExecution.task_id == task.id)
        execution = TaskExecution(
            id=uuid.uuid4(),
            task_id=task.id,
            plan_id=stored.id,
            number=(await self.db.execute(count)).scalar_one() + 1,
        )
        self.db.add(execution)

        async def report(message: str) -> None:
            await self._report(task, TaskStatus.EXECUTING, message)

        await report("Preparing an isolated checkout")
        token = await GitHubConnectionService(self.db, self.settings).token(task.workspace_id)
        executor: PlanExecutor | None = None
        try:
            async with checkout(
                self.settings, repo.full_name, commit=stored.base_commit, token=token
            ) as git:
                executor = PlanExecutor(
                    self.db, self.settings, self.gateway, task, repo, plan, git, report
                )
                outcome = await executor.run()
        except BaseException as exc:
            execution.status = "cancelled" if isinstance(exc, TaskCancelledError) else "failed"
            execution.error = str(exc)[:2000] or type(exc).__name__
            execution.test_runs = executor.test_runs if executor else []
            execution.finished_at = datetime.now(UTC)
            await self.db.commit()
            if isinstance(exc, ExecutionError):
                raise ValidationError(str(exc)) from exc
            raise
        execution.patch, execution.patch_hash = outcome.patch, outcome.patch_hash
        execution.files, execution.test_runs = outcome.files, outcome.test_runs
        execution.repair_attempts = outcome.repair_attempts
        execution.verification = outcome.verification
        execution.finished_at = datetime.now(UTC)
        execution.status = "failed" if outcome.problems else "succeeded"
        if outcome.problems:
            problems = " ".join(outcome.problems)
            execution.error = problems
            await self.db.flush()
            await transition(
                self.db, task, TaskStatus.FAILED, "The patch did not pass", error=problems
            )
        else:
            await self.db.flush()
            await transition(self.db, task, TaskStatus.READY, "The patch is ready for review")
        await self.db.commit()

    async def publish(self, task_id: uuid.UUID, execution_id: uuid.UUID) -> None:
        """Push the approved patch and open the draft pull request."""
        task, repo = await self._load(task_id, TaskStatus.PUBLISHING)
        execution = await self.db.get_one(TaskExecution, execution_id)
        plan = await self.db.get_one(TaskPlan, execution.plan_id)
        patch_hash = execution.patch_hash or ""
        if not await self.service._is_approved(task.id, "publish", patch_hash):
            raise ValidationError("Publishing this patch is not approved.")
        connection = GitHubConnectionService(self.db, self.settings)
        token = await connection.token(task.workspace_id)
        if token is None:
            raise ValidationError("Connect GitHub in Settings first.")
        github = await connection.require_client(task.workspace_id)
        branch, number, url = await publish(
            self.settings, github, token, repo, task, plan, execution, patch_hash
        )
        task.branch_name, task.pr_number, task.pr_url = branch, number, url
        await self.db.flush()
        await transition(
            self.db, task, TaskStatus.COMPLETED, f"Draft pull request #{number} opened"
        )
        self.db.add(
            AuditLog(
                workspace_id=task.workspace_id,
                user_id=None,
                action="task.published",
                table_name="tasks",
                record_id=task.id,
                changes={"pull": number, "branch": branch, "hash": patch_hash},
            )
        )
        await self.db.commit()


async def fail_task(db: AsyncSession, task_id: uuid.UUID, error: str) -> None:
    """Final failure of a job. A failed publish keeps the patch ready for another attempt."""
    task = await db.get(Task, task_id)
    if task is None:
        return
    if task.status == TaskStatus.PUBLISHING:
        await transition(db, task, TaskStatus.READY, "Publishing failed", error=error)
    elif task.status in {TaskStatus.PLANNING, TaskStatus.EXECUTING}:
        await transition(db, task, TaskStatus.FAILED, "The task failed", error=error)
