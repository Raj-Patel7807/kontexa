"""Task states and the transitions between them."""

from enum import StrEnum

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.events import record_event
from kontexa.core.exceptions import ConflictError
from kontexa.database.models import Task


class TaskStatus(StrEnum):
    """Where a task is in its life cycle."""

    PLANNING = "planning"
    PLAN_REVIEW = "plan_review"  # waits for a person to approve the plan
    EXECUTING = "executing"
    READY = "ready"  # waits for a person to approve publishing
    PUBLISHING = "publishing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


_S = TaskStatus
TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    _S.PLANNING: {_S.PLAN_REVIEW, _S.FAILED, _S.CANCELLED},
    _S.PLAN_REVIEW: {_S.PLANNING, _S.EXECUTING, _S.CANCELLED},
    _S.EXECUTING: {_S.READY, _S.FAILED, _S.CANCELLED},
    _S.READY: {_S.PUBLISHING, _S.EXECUTING, _S.PLANNING, _S.CANCELLED},
    _S.PUBLISHING: {_S.COMPLETED, _S.READY},
    _S.COMPLETED: set(),
    _S.FAILED: {_S.PLANNING, _S.EXECUTING, _S.CANCELLED},
    _S.CANCELLED: {_S.PLANNING},
}


async def transition(
    db: AsyncSession, task: Task, target: TaskStatus, message: str, *, error: str | None = None
) -> None:
    """Move a task atomically, so two requests cannot both act on the same state."""
    current = TaskStatus(task.status)
    if target not in TRANSITIONS[current]:
        raise ConflictError(f"A task that is {current.value} cannot become {target.value}.")
    stmt = (
        update(Task)
        .where(Task.id == task.id, Task.status == current.value)
        .values(status=target.value, error=error)
        .returning(Task.id)
        .execution_options(synchronize_session=False)
    )
    if (await db.execute(stmt)).scalar_one_or_none() is None:
        raise ConflictError("The task was changed by someone else. Reload and try again.")
    await db.refresh(task)
    task_event(db, task, message, type="task.status")


def task_event(
    db: AsyncSession,
    task: Task,
    message: str,
    *,
    type: str = "task.progress",  # noqa: A002
    data: dict | None = None,
) -> None:
    """Add a line to the task's timeline."""
    record_event(
        db,
        workspace_id=task.workspace_id,
        repository_id=task.repository_id,
        task_id=task.id,
        type=type,
        message=message,
        data={"status": task.status, **(data or {})},
    )
