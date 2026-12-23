"""The life cycle of a repository's index and the progress record users see.

States (`repositories.index_status`):

    queued ──► indexing ──► ready
      │           │  └────► failed
      │           └► cancelling ──► cancelled
      └────────────────────────────► cancelled

A new operation (sync, retry, resume, re-index) puts any state except `cancelling` back to
`queued`. Only the worker moves a repository to `indexing`, and only while nobody has asked it to
stop, so a cancelled or stopping index never starts running again by itself.

While indexing, `index_progress.stage` names the step: fetching, scanning, parsing, storing,
building_graph, embedding. Counters are only set once they are known; a missing total means the
work cannot be measured yet.
"""

import time
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kontexa.core.events import record_event
from kontexa.database.models import Repository

IndexStatus = Literal["queued", "indexing", "cancelling", "cancelled", "ready", "failed"]
Stage = Literal["fetching", "scanning", "parsing", "storing", "building_graph", "embedding"]

ACTIVE: frozenset[str] = frozenset({"queued", "indexing", "cancelling"})
STOPPING: frozenset[str] = frozenset({"cancelling", "cancelled"})
# Live updates are throttled; the stored record is always current.
EVENT_INTERVAL_SECONDS = 1.0


class IndexCancelledError(Exception):
    """Somebody asked the running index to stop, or the repository was removed."""


def now_iso() -> str:
    return datetime.now(UTC).isoformat()


def queued_progress(*, force: bool) -> dict[str, Any]:
    return {"stage": None, "queued_at": now_iso(), "force": force}


class ProgressTracker:
    """Writes the progress of one run and stops it when cancellation was requested.

    Each checkpoint uses its own short transaction, so it can run while the index changes are
    still uncommitted: those touch other tables, and the repository row only at the very end.
    """

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        repo: Repository,
        *,
        force: bool,
        attempt: int = 1,
    ) -> None:
        self.sessions = sessions
        self.repository_id: uuid.UUID = repo.id
        self.workspace_id: uuid.UUID = repo.workspace_id
        started = now_iso()
        self.data: dict[str, Any] = {
            "stage": None,
            "started_at": started,
            "queued_at": (repo.index_progress or {}).get("queued_at", started),
            "force": force,
            "attempt": attempt,
        }
        self._last_event = 0.0

    async def start(self) -> bool:
        """Move the repository to `indexing`. False if it was stopped before the run began."""
        async with self.sessions() as db:
            stmt = (
                update(Repository)
                .where(
                    Repository.id == self.repository_id,
                    Repository.index_status.not_in(STOPPING),
                )
                .values(index_status="indexing", index_error=None, index_progress=self.data)
                .returning(Repository.id)
            )
            started = (await db.execute(stmt)).scalar_one_or_none() is not None
            if started:
                self._event(db, "repository.indexing", "Indexing started", force=True)
            await db.commit()
            return started

    async def checkpoint(
        self, stage: Stage | None = None, *, invalidate_search: bool = False, **counts: Any
    ) -> None:
        """Record progress; raises IndexCancelledError if a stop was requested in the meantime."""
        changed_stage = stage is not None and stage != self.data["stage"]
        if changed_stage:
            self.data["stage"] = stage
            self.data["stage_started_at"] = now_iso()
        self.data.update(counts)
        self.data["updated_at"] = now_iso()
        values: dict[str, Any] = {"index_progress": self.data}
        if invalidate_search:
            # New vectors change search results, so cached results must not be reused.
            values["index_version"] = Repository.index_version + 1
        async with self.sessions() as db:
            stmt = (
                update(Repository)
                .where(Repository.id == self.repository_id)
                .values(**values)
                .returning(Repository.index_status)
            )
            status = (await db.execute(stmt)).scalar_one_or_none()
            if status is None or status in STOPPING:
                await db.rollback()
                raise IndexCancelledError
            self._event(db, "repository.progress", _describe(self.data), force=changed_stage)
            await db.commit()

    async def finish(self, *, commit: str, warning: str | None, message: str) -> None:
        """Mark the index ready. A stop that arrives after the last step is too late to apply."""
        self.data["stage"] = None
        self.data["finished_at"] = now_iso()
        async with self.sessions() as db:
            stmt = (
                update(Repository)
                .where(
                    Repository.id == self.repository_id,
                    Repository.index_status.in_(("indexing", "cancelling")),
                )
                .values(
                    index_status="ready",
                    index_error=None,
                    index_warning=warning,
                    indexed_commit=commit,
                    indexed_at=datetime.now(UTC),
                    index_progress=self.data,
                    index_version=Repository.index_version + 1,
                )
                .returning(Repository.id)
            )
            if (await db.execute(stmt)).scalar_one_or_none() is not None:
                self._event(db, "repository.indexed", message, force=True)
            await db.commit()

    async def cancelled(self) -> None:
        """Acknowledge a stop request. Work committed before it, such as vectors, is kept."""
        self.data["finished_at"] = now_iso()
        async with self.sessions() as db:
            stmt = (
                update(Repository)
                .where(Repository.id == self.repository_id, Repository.index_status.in_(ACTIVE))
                .values(index_status="cancelled", index_progress=self.data)
                .returning(Repository.id)
            )
            if (await db.execute(stmt)).scalar_one_or_none() is not None:
                self._event(db, "repository.cancelled", "Indexing stopped", force=True)
            await db.commit()

    def _event(self, db: AsyncSession, kind: str, message: str, *, force: bool) -> None:
        clock = time.monotonic()
        if not force and clock - self._last_event < EVENT_INTERVAL_SECONDS:
            return
        self._last_event = clock
        record_event(
            db,
            workspace_id=self.workspace_id,
            repository_id=self.repository_id,
            type=kind,
            message=message,
            data={"progress": self.data},
        )


def _describe(progress: dict[str, Any]) -> str:
    stage = progress.get("stage")
    if stage == "parsing" and progress.get("files_changed"):
        return f"Parsed {progress.get('files_parsed', 0)} of {progress['files_changed']} files"
    if stage == "embedding" and progress.get("chunks_total"):
        return (
            f"Embedded {progress.get('chunks_embedded', 0)} of {progress['chunks_total']} "
            "code sections"
        )
    return {
        "fetching": "Fetching the repository",
        "scanning": "Finding the files to index",
        "parsing": "Parsing the code",
        "storing": "Saving files, symbols and code sections",
        "building_graph": "Linking symbols",
        "embedding": "Embedding code sections",
    }.get(str(stage), "Indexing")
