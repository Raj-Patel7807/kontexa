"""What each kind of job does, and how its final failure is shown to users."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kontexa.ai.gateway import AIGateway
from kontexa.analysis.service import notify_finding, run_analysis, run_investigation
from kontexa.core.config import Settings
from kontexa.core.events import record_event
from kontexa.database.models import AnalysisFinding, AnalysisRun, Job, Repository
from kontexa.repositories.indexer import RepositoryIndexer
from kontexa.tasks.service import TaskCancelledError, TaskRunner, fail_task


@dataclass
class JobContext:
    """Everything a handler needs."""

    job: Job
    sessions: async_sessionmaker[AsyncSession]
    settings: Settings
    gateway: AIGateway

    def id(self, name: str) -> uuid.UUID:
        return uuid.UUID(self.job.payload[name])


async def _index(ctx: JobContext) -> None:
    indexer = RepositoryIndexer(ctx.sessions, ctx.settings, ctx.gateway)
    await indexer.run(ctx.id("repository_id"), force=bool(ctx.job.payload.get("force")))


async def _analysis(ctx: JobContext) -> None:
    async with ctx.sessions() as db:
        await run_analysis(db, ctx.settings, ctx.gateway, ctx.id("run_id"))


async def _investigate(ctx: JobContext) -> None:
    async with ctx.sessions() as db:
        await run_investigation(
            db, ctx.settings, ctx.gateway, ctx.id("finding_id"), ctx.id("user_id")
        )


def _task(phase: str, *arguments: str) -> Callable[[JobContext], Awaitable[None]]:
    async def handler(ctx: JobContext) -> None:
        async with ctx.sessions() as db:
            runner = TaskRunner(db, ctx.settings, ctx.gateway)
            try:
                await getattr(runner, phase)(*(ctx.id(a) for a in ("task_id", *arguments)))
            except TaskCancelledError:
                return

    return handler


HANDLERS: dict[str, Callable[[JobContext], Awaitable[None]]] = {
    "index": _index,
    "analysis": _analysis,
    "investigate": _investigate,
    "task.plan": _task("plan"),
    "task.execute": _task("execute", "plan_id"),
    "task.publish": _task("publish", "execution_id"),
}


async def mark_failed(db: AsyncSession, job: Job, error: str) -> None:
    """Show a job's final failure on the object it worked on."""
    payload = job.payload
    if job.kind == "index":
        repo = await db.get(Repository, uuid.UUID(payload["repository_id"]))
        if repo is not None:
            repo.index_status, repo.index_error = "failed", error
            record_event(
                db,
                workspace_id=repo.workspace_id,
                repository_id=repo.id,
                type="repository.failed",
                message=error,
            )
    elif job.kind == "analysis":
        run = await db.get(AnalysisRun, uuid.UUID(payload["run_id"]))
        if run is not None:
            run.status, run.error = "failed", error
            record_event(
                db,
                workspace_id=job.workspace_id,
                repository_id=run.repository_id,
                type="analysis.updated",
                message=error,
                data={"run_id": str(run.id), "kind": run.kind, "status": "failed"},
            )
    elif job.kind == "investigate":
        finding = await db.get(AnalysisFinding, uuid.UUID(payload["finding_id"]))
        if finding is not None:
            finding.investigation = {"status": "failed", "error": error}
            repo = await db.get_one(Repository, finding.repository_id)
            notify_finding(db, repo, finding)
    elif job.kind.startswith("task."):
        await fail_task(db, uuid.UUID(payload["task_id"]), error)
