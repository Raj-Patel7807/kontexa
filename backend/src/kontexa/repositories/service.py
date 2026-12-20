"""Connect, configure and remove repositories."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.config import Settings
from kontexa.core.events import record_event
from kontexa.core.exceptions import ConflictError, ResourceNotFoundError, ValidationError
from kontexa.database.models import AuditLog, Repository
from kontexa.github.connection import GitHubConnectionService
from kontexa.worker.queue import enqueue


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
            index_status="pending",
            settings={},
        )
        self.db.add(repo)
        self._audit(repo, user_id, "repository.connected")
        await self.db.flush()
        await self.sync(repo)
        return repo

    async def sync(self, repo: Repository, *, force: bool = False) -> None:
        """Queue an index run. Repeated requests share one waiting job."""
        if repo.index_status != "indexing":
            repo.index_status = "pending"
        await enqueue(
            self.db,
            workspace_id=repo.workspace_id,
            kind="index",
            payload={"repository_id": str(repo.id), "force": force},
            dedupe_key=f"index:{repo.id}",
        )
        record_event(
            self.db,
            workspace_id=repo.workspace_id,
            repository_id=repo.id,
            type="repository.queued",
            message=f"Sync of {repo.branch} requested",
        )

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
