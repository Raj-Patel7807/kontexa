"""Append events that are streamed to browsers and shown as task timelines."""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.database.models import Event


def record_event(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    type: str,  # noqa: A002
    message: str = "",
    repository_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    """Add an event to the caller's transaction, so it is visible only if the change is."""
    db.add(
        Event(
            workspace_id=workspace_id,
            repository_id=repository_id,
            task_id=task_id,
            type=type,
            message=message,
            data=data or {},
        )
    )
