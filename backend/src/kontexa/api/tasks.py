"""Agent tasks and the human decisions they need."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from kontexa.api.deps import (
    Csrf,
    WorkspaceAdmin,
    WorkspaceContext,
    WorkspaceMember,
    WorkspaceViewer,
)
from kontexa.database.models import Event, Repository, Task, TaskApproval, User
from kontexa.repositories.service import RepositoryService
from kontexa.tasks.service import TaskService
from kontexa.tasks.state import TaskStatus

router = APIRouter(prefix="/workspaces/{workspace_id}/tasks", tags=["Tasks"])


class _FromModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TaskCreate(BaseModel):
    """A task described in words, or taken from an issue or a finding."""

    repository_id: uuid.UUID
    title: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=20_000)
    issue_number: int | None = Field(default=None, gt=0)
    finding_id: uuid.UUID | None = None


class TaskOut(_FromModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    title: str
    description: str
    source: Literal["prompt", "issue", "finding"]
    issue_number: int | None
    finding_id: uuid.UUID | None
    status: TaskStatus
    error: str | None
    branch_name: str | None
    pr_number: int | None
    pr_url: str | None
    created_at: datetime
    updated_at: datetime


class TaskSummary(TaskOut):
    repository: str


class PlanOut(_FromModel):
    id: uuid.UUID
    version: int
    plan_hash: str
    base_commit: str
    content: dict
    feedback: str | None
    created_at: datetime


class ExecutionOut(_FromModel):
    id: uuid.UUID
    number: int
    status: str
    patch: str | None
    patch_hash: str | None
    files: list[dict]
    test_runs: list[dict]
    repair_attempts: int
    verification: dict | None
    error: str | None
    started_at: datetime
    finished_at: datetime | None


class ApprovalOut(BaseModel):
    action: str
    decision: str
    user: str | None
    comment: str | None
    created_at: datetime


class TimelineEntry(_FromModel):
    id: int
    type: str
    message: str
    created_at: datetime


class TaskDetail(TaskSummary):
    plan: PlanOut | None
    execution: ExecutionOut | None
    approvals: list[ApprovalOut]
    timeline: list[TimelineEntry]


class PlanApproval(BaseModel):
    """The hash proves which version the person saw."""

    plan_hash: str = Field(min_length=64, max_length=64)


class PublishApproval(BaseModel):
    patch_hash: str = Field(min_length=64, max_length=64)


class ChangeRequest(BaseModel):
    feedback: str = Field(min_length=3, max_length=5000)


async def _detail(ctx: WorkspaceContext, task: Task) -> TaskDetail:
    await ctx.db.flush()
    await ctx.db.refresh(task)
    service = TaskService(ctx.db, ctx.settings)
    repo = await ctx.db.get_one(Repository, task.repository_id)
    plan = await service.latest_plan(task.id)
    execution = await service.latest_execution(task.id)
    approvals = await ctx.db.execute(
        select(TaskApproval, User.name, User.email)
        .outerjoin(User, User.id == TaskApproval.user_id)
        .where(TaskApproval.task_id == task.id)
        .order_by(TaskApproval.created_at)
    )
    timeline = await ctx.db.execute(
        select(Event).where(Event.task_id == task.id).order_by(Event.id.desc()).limit(200)
    )
    return TaskDetail(
        **TaskOut.model_validate(task).model_dump(),
        repository=repo.full_name,
        plan=PlanOut.model_validate(plan) if plan else None,
        execution=ExecutionOut.model_validate(execution) if execution else None,
        approvals=[
            ApprovalOut(
                action=a.action,
                decision=a.decision,
                user=name or email,
                comment=a.comment,
                created_at=a.created_at,
            )
            for a, name, email in approvals
        ],
        timeline=[TimelineEntry.model_validate(e) for e in reversed(timeline.scalars().all())],
    )


@router.get("")
async def list_tasks(
    ctx: WorkspaceViewer,
    repository_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[TaskSummary]:
    """Tasks of the workspace, newest first."""
    stmt = (
        select(Task, Repository.full_name)
        .join(Repository, Repository.id == Task.repository_id)
        .where(Task.workspace_id == ctx.workspace_id)
        .order_by(Task.created_at.desc())
        .limit(limit)
    )
    if repository_id:
        stmt = stmt.where(Task.repository_id == repository_id)
    return [
        TaskSummary(**TaskOut.model_validate(task).model_dump(), repository=name)
        for task, name in await ctx.db.execute(stmt)
    ]


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED, dependencies=[Csrf])
async def create_task(payload: TaskCreate, ctx: WorkspaceMember) -> Task:
    """Create a task. The agent starts planning; nothing is modified."""
    repo = await RepositoryService(ctx.db, ctx.settings).get(
        ctx.workspace_id, payload.repository_id
    )
    return await TaskService(ctx.db, ctx.settings).create(
        repo, ctx.user.id, **payload.model_dump(exclude={"repository_id"})
    )


@router.get("/{task_id}")
async def get_task(ctx: WorkspaceViewer, task_id: uuid.UUID) -> TaskDetail:
    """A task with its current plan, latest execution, decisions and timeline."""
    task = await TaskService(ctx.db, ctx.settings).get(ctx.workspace_id, task_id)
    return await _detail(ctx, task)


@router.post("/{task_id}/approve-plan", dependencies=[Csrf])
async def approve_plan(
    payload: PlanApproval, ctx: WorkspaceAdmin, task_id: uuid.UUID
) -> TaskDetail:
    """Approve the plan and start the execution."""
    service = TaskService(ctx.db, ctx.settings)
    task = await service.get(ctx.workspace_id, task_id)
    await service.approve_plan(task, ctx.user.id, payload.plan_hash)
    return await _detail(ctx, task)


@router.post("/{task_id}/request-changes", dependencies=[Csrf])
async def request_changes(
    payload: ChangeRequest, ctx: WorkspaceMember, task_id: uuid.UUID
) -> TaskDetail:
    """Ask for a new plan that takes the feedback into account."""
    service = TaskService(ctx.db, ctx.settings)
    task = await service.get(ctx.workspace_id, task_id)
    await service.request_changes(task, ctx.user.id, payload.feedback)
    return await _detail(ctx, task)


@router.post("/{task_id}/retry", dependencies=[Csrf])
async def retry_task(ctx: WorkspaceMember, task_id: uuid.UUID) -> TaskDetail:
    """Run the failed phase again."""
    service = TaskService(ctx.db, ctx.settings)
    task = await service.get(ctx.workspace_id, task_id)
    await service.retry(task)
    return await _detail(ctx, task)


@router.post("/{task_id}/cancel", dependencies=[Csrf])
async def cancel_task(ctx: WorkspaceMember, task_id: uuid.UUID) -> TaskDetail:
    """Stop the task."""
    service = TaskService(ctx.db, ctx.settings)
    task = await service.get(ctx.workspace_id, task_id)
    await service.cancel(task)
    return await _detail(ctx, task)


@router.post("/{task_id}/publish", dependencies=[Csrf])
async def publish_task(
    payload: PublishApproval, ctx: WorkspaceAdmin, task_id: uuid.UUID
) -> TaskDetail:
    """Approve the patch and open a draft pull request."""
    service = TaskService(ctx.db, ctx.settings)
    task = await service.get(ctx.workspace_id, task_id)
    await service.approve_publish(task, ctx.user.id, payload.patch_hash)
    return await _detail(ctx, task)
