"""Connect, configure and remove repositories."""

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.config import Settings
from kontexa.core.events import record_event
from kontexa.core.exceptions import ConflictError, ResourceNotFoundError, ValidationError
from kontexa.database.models import AuditLog, Job, Repository
from kontexa.github.connection import GitHubConnectionService
from kontexa.repositories.progress import ACTIVE, now_iso, queued_progress
from kontexa.worker.queue import cancel_queued, enqueue, has_live_job


class RepositoryService:
    """Operations on the repositories of one workspace."""

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def list(self, workspace_id: uuid.UUID) -> list[Repository]:
        stmt = (
            select(Repository)
            .where(Repository.workspace_id == workspace_id)
            .order_by(Repository.full_name)
        )
        return [*(await self.db.execute(stmt)).scalars()]

    async def get(self, workspace_id: uuid.UUID, repository_id: uuid.UUID) -> Repository:
        repo = await self.db.get(Repository, repository_id)
        if repo is None or repo.workspace_id != workspace_id:
            raise ResourceNotFoundError("Repository not found.")
        return repo

    async def connect(
        self, workspace_id: uuid.UUID, user_id: uuid.UUID, full_name: str, branch: str | None
    ) -> Repository:
        """Add a GitHub repository and index it."""
        github = await GitHubConnectionService(self.db, self.settings).client(workspace_id)
        data = await github.get_repository(full_name)
        name = str(data["full_name"])
        stmt = select(Repository.id).where(
            Repository.workspace_id == workspace_id, Repository.full_name == name
        )
        if (await self.db.execute(stmt)).first():
            raise ConflictError(f"{name} is already connected.")
        if branch and branch not in await github.list_branches(name):
            raise ValidationError(f"{name} has no branch {branch!r}.")
        repo = Repository(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            full_name=name,
            description=data.get("description"),
            private=bool(data["private"]),
            default_branch=data["default_branch"],
            branch=branch or data["default_branch"],
            index_status="queued",
            index_progress=queued_progress(force=False),
            settings={},
        )
        self.db.add(repo)
        self._audit(repo, user_id, "repository.connected")
        await self.db.flush()
        await self.sync(repo)
        return repo

    async def sync(self, repo: Repository, *, force: bool = False) -> None:
        """Queue an index run: a first index, a sync, a retry, a resume or (force) a full rebuild.

        Repeated requests share one waiting job. A run that is under way finishes first; the
        queued job then brings the index up to date. Unchanged files and existing vectors are
        reused unless `force` is set.
        """
        status = await self._lock(repo)
        if status == "cancelling":
            raise ConflictError(
                "Indexing is stopping. Start it again once it has stopped.", code="INDEX_STOPPING"
            )
        key = _index_key(repo)
        queued = await enqueue(
            self.db,
            workspace_id=repo.workspace_id,
            kind="index",
            payload={"repository_id": str(repo.id), "force": force},
            dedupe_key=key,
        )
        if not queued and force:  # upgrade the waiting job to a full rebuild
            await self.db.execute(
                update(Job)
                .where(Job.dedupe_key == key, Job.status == "queued")
                .values(payload={"repository_id": str(repo.id), "force": True})
            )
        if status != "indexing":
            repo.index_status = "queued"
            repo.index_error = None
            repo.index_progress = queued_progress(force=force)
        record_event(
            self.db,
            workspace_id=repo.workspace_id,
            repository_id=repo.id,
            type="repository.queued",
            message=f"{'Full re-index' if force else 'Sync'} of {repo.branch} requested",
            data={"progress": repo.index_progress},
        )

    async def cancel(self, repo: Repository, user_id: uuid.UUID) -> None:
        """Stop indexing. A waiting run is withdrawn; a running one stops at its next step.

        The worker checks for the request between files and between embedding batches. Changes
        it had not committed are discarded, so the previous index stays intact; vectors already
        stored are kept and reused when indexing resumes.
        """
        status = await self._lock(repo)
        if status == "cancelling":
            return
        if status not in ACTIVE:
            raise ConflictError("Indexing is not running.", code="INDEX_NOT_RUNNING")
        key = _index_key(repo)
        await cancel_queued(self.db, key)
        running = await has_live_job(self.db, key)
        # Without a live worker nobody would acknowledge the request, so it applies at once.
        repo.index_status = "cancelling" if running else "cancelled"
        progress = {**repo.index_progress, "cancel_requested_at": now_iso()}
        if not running:
            progress["finished_at"] = progress["cancel_requested_at"]
        repo.index_progress = progress
        self._audit(repo, user_id, "repository.index_stopped")
        record_event(
            self.db,
            workspace_id=repo.workspace_id,
            repository_id=repo.id,
            type=f"repository.{repo.index_status}",
            message="Stopping indexing" if running else "Indexing stopped",
            data={"progress": progress},
        )

    async def _lock(self, repo: Repository) -> str:
        """Lock the row against concurrent state changes and return the current status.

        Only the columns the worker writes are read back, so unsaved changes to `repo` stay.
        """
        stmt = (
            select(Repository.index_status, Repository.index_progress)
            .where(Repository.id == repo.id)
            .with_for_update()
        )
        repo.index_status, repo.index_progress = (await self.db.execute(stmt)).one()
        return repo.index_status

    async def switch_branch(self, repo: Repository, branch: str) -> None:
        """Index another branch and use it as the base for tasks."""
        github = await GitHubConnectionService(self.db, self.settings).client(repo.workspace_id)
        if branch not in await github.list_branches(repo.full_name):
            raise ValidationError(f"{repo.full_name} has no branch {branch!r}.")
        repo.branch = branch
        await self.sync(repo)

    async def remove(self, repo: Repository, user_id: uuid.UUID) -> None:
        """Delete the repository with its index, chats, analyses and tasks."""
        self._audit(repo, user_id, "repository.removed")
        await self.db.delete(repo)

    def _audit(self, repo: Repository, user_id: uuid.UUID, action: str) -> None:
        self.db.add(
            AuditLog(
                workspace_id=repo.workspace_id,
                user_id=user_id,
                action=action,
                table_name="repositories",
                record_id=repo.id,
                changes={"full_name": repo.full_name},
            )
        )


def _index_key(repo: Repository) -> str:
    return f"index:{repo.id}"
