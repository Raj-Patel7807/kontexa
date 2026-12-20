"""Create, run and publish analyses."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.analysis.engine import AnalysisEngine
from kontexa.core.config import Settings
from kontexa.core.events import record_event
from kontexa.core.exceptions import ConflictError, ResourceNotFoundError, ValidationError
from kontexa.database.models import AnalysisFinding, AnalysisRun, AuditLog, Repository
from kontexa.github.connection import GitHubConnectionService
from kontexa.repositories.files import get_file
from kontexa.worker.queue import enqueue

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
MAX_DIFF_INPUT = 400_000


class AnalysisService:
    """Database operations around the analysis engine."""

    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def create(
        self, repo: Repository, user_id: uuid.UUID | None, kind: str, target: dict
    ) -> AnalysisRun:
        """Validate the target and queue the analysis."""
        if kind == "review":
            chosen = [key for key in ("pull", "commit", "diff") if target.get(key)]
            if len(chosen) != 1:
                raise ValidationError("Choose one pull request, commit or diff to review.")
            if len(target.get("diff") or "") > MAX_DIFF_INPUT:
                raise ValidationError("The diff is too large to review.")
        else:
            if not target.get("path"):
                raise ValidationError("Choose a file to analyse.")
            await get_file(self.db, repo.id, target["path"])
        run = AnalysisRun(
            id=uuid.uuid4(),
            repository_id=repo.id,
            created_by=user_id,
            kind=kind,
            status="queued",
            target={key: value for key, value in target.items() if value},
        )
        self.db.add(run)
        await self.db.flush()
        await enqueue(
            self.db,
            workspace_id=repo.workspace_id,
            kind="analysis",
            payload={"run_id": str(run.id)},
            dedupe_key=f"analysis:{run.id}",
        )
        return run

    async def get(self, repository_id: uuid.UUID, run_id: uuid.UUID) -> AnalysisRun:
        run = await self.db.get(AnalysisRun, run_id)
        if run is None or run.repository_id != repository_id:
            raise ResourceNotFoundError("Analysis not found.")
        return run

    async def findings(self, run_id: uuid.UUID) -> list[AnalysisFinding]:
        stmt = select(AnalysisFinding).where(AnalysisFinding.run_id == run_id)
        rows = (await self.db.execute(stmt)).scalars()
        return sorted(rows, key=lambda f: (SEVERITY_ORDER[f.severity], f.path, f.start_line))

    async def finding(self, repository_id: uuid.UUID, finding_id: uuid.UUID) -> AnalysisFinding:
        finding = await self.db.get(AnalysisFinding, finding_id)
        if finding is None or finding.repository_id != repository_id:
            raise ResourceNotFoundError("Finding not found.")
        return finding

    async def request_investigation(
        self, repo: Repository, finding: AnalysisFinding, user_id: uuid.UUID
    ) -> None:
        """Queue a deeper check of a finding."""
        if (finding.investigation or {}).get("status") == "running":
            raise ConflictError("This finding is already being investigated.")
        finding.investigation = {"status": "running"}
        await enqueue(
            self.db,
            workspace_id=repo.workspace_id,
            kind="investigate",
            payload={"finding_id": str(finding.id), "user_id": str(user_id)},
            dedupe_key=f"investigate:{finding.id}",
        )

    async def publish_review(
        self, repo: Repository, run: AnalysisRun, user_id: uuid.UUID
    ) -> dict[str, str]:
        """Post the open findings as a review comment on the pull request."""
        number = run.target.get("pull")
        if run.kind != "review" or run.status != "done" or not number or run.result is None:
            raise ValidationError("Only finished pull request reviews can be published.")
        if run.result.get("published_url"):
            raise ConflictError("This review has already been published.")
        github = await GitHubConnectionService(self.db, self.settings).require_client(
            repo.workspace_id
        )
        pull = await github.get_pull(repo.full_name, number)
        if pull["head"]["sha"] != run.commit_sha:
            raise ConflictError("The pull request has new commits. Review it again first.")
        comments = []
        for finding in await self.findings(run.id):
            if finding.status != "open":
                continue
            comment = {
                "path": finding.path,
                "line": finding.end_line,
                "side": "RIGHT",
                "body": f"**{finding.severity.upper()} · {finding.title}**\n\n{finding.description}"
                + (f"\n\n**Suggestion:** {finding.suggestion}" if finding.suggestion else ""),
            }
            if finding.end_line > finding.start_line:
                comment |= {"start_line": finding.start_line, "start_side": "RIGHT"}
            comments.append(comment)
        body = f"**Kontexa review · {run.result['risk']} risk**\n\n{run.result['summary']}"
        review = await github.create_review(
            repo.full_name, number, commit=run.commit_sha or "", body=body, comments=comments
        )
        url = str(review["html_url"])
        run.result = run.result | {"published_url": url}
        self.db.add(
            AuditLog(
                workspace_id=repo.workspace_id,
                user_id=user_id,
                action="review.published",
                table_name="analysis_runs",
                record_id=run.id,
                changes={"pull": number, "comments": len(comments)},
            )
        )
        return {"url": url}


async def run_analysis(
    db: AsyncSession, settings: Settings, gateway: AIGateway, run_id: uuid.UUID
) -> None:
    """Worker side of `create`. A repeated run replaces the findings of the first."""
    run = await db.get(AnalysisRun, run_id)
    if run is None or run.status == "done":
        return
    repo = await db.get_one(Repository, run.repository_id)
    run.status = "running"
    _notify(db, repo, run)
    await db.commit()

    github = await GitHubConnectionService(db, settings).client(repo.workspace_id)
    engine = AnalysisEngine(db, gateway, github, repo, run.created_by)
    outcome = await engine.run(run.kind, run.target)
    for finding in outcome.findings:
        finding.run_id = run.id
    db.add_all(outcome.findings)
    run.result, run.commit_sha = outcome.result, outcome.commit
    run.status, run.finished_at = "done", datetime.now(UTC)
    _notify(db, repo, run)
    await db.commit()


async def run_investigation(
    db: AsyncSession,
    settings: Settings,
    gateway: AIGateway,
    finding_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Worker side of `request_investigation`."""
    finding = await db.get(AnalysisFinding, finding_id)
    if finding is None:
        return
    repo = await db.get_one(Repository, finding.repository_id)
    github = await GitHubConnectionService(db, settings).client(repo.workspace_id)
    verdict = await AnalysisEngine(db, gateway, github, repo, user_id).investigate(finding)
    finding.investigation = {"status": "done", **verdict}
    notify_finding(db, repo, finding)
    await db.commit()


def _notify(db: AsyncSession, repo: Repository, run: AnalysisRun) -> None:
    record_event(
        db,
        workspace_id=repo.workspace_id,
        repository_id=repo.id,
        type="analysis.updated",
        message=f"{run.kind.capitalize()} analysis {run.status}",
        data={"run_id": str(run.id), "kind": run.kind, "status": run.status},
    )


def notify_finding(db: AsyncSession, repo: Repository, finding: AnalysisFinding) -> None:
    """Tell open pages that a finding changed."""
    record_event(
        db,
        workspace_id=repo.workspace_id,
        repository_id=repo.id,
        type="finding.updated",
        message=finding.title,
        data={"finding_id": str(finding.id), "run_id": str(finding.run_id)},
    )
