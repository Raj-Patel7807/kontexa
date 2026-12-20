"""Explain code, find bugs, generate tests and review changes."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from kontexa.analysis.service import AnalysisService
from kontexa.api.deps import (
    Csrf,
    RepositoryAdmin,
    RepositoryContext,
    RepositoryMember,
    RepositoryViewer,
)
from kontexa.database.models import AnalysisFinding, AnalysisRun

router = APIRouter(
    prefix="/workspaces/{workspace_id}/repositories/{repository_id}", tags=["Analysis"]
)
Kind = Literal["explain", "bugs", "tests", "review"]


class AnalysisTarget(BaseModel):
    """A file or symbol, or for reviews one of pull, commit and diff."""

    path: str | None = Field(default=None, max_length=1000)
    symbol_id: uuid.UUID | None = None
    symbol: str | None = Field(default=None, max_length=300, description="Name for display")
    pull: int | None = Field(default=None, gt=0)
    commit: str | None = Field(default=None, pattern=r"^[0-9a-f]{7,64}$")
    diff: str | None = None


class AnalysisCreate(BaseModel):
    kind: Kind
    target: AnalysisTarget


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    run_id: uuid.UUID
    path: str
    start_line: int
    end_line: int
    severity: Literal["critical", "high", "medium", "low"]
    category: str
    title: str
    description: str
    suggestion: str | None
    source: Literal["static", "model", "both"]
    rule_id: str | None
    confidence: float
    status: Literal["open", "resolved", "dismissed"]
    investigation: dict | None


class AnalysisOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: Kind
    status: Literal["queued", "running", "done", "failed"]
    target: dict
    commit_sha: str | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class AnalysisSummary(AnalysisOut):
    finding_count: int


class AnalysisDetail(AnalysisOut):
    result: dict | None
    findings: list[FindingOut]


class FindingUpdate(BaseModel):
    status: Literal["open", "resolved", "dismissed"]


async def _detail(ctx: RepositoryContext, run: AnalysisRun) -> AnalysisDetail:
    findings = await AnalysisService(ctx.db, ctx.settings).findings(run.id)
    return AnalysisDetail(
        **AnalysisOut.model_validate(run).model_dump(),
        result=run.result,
        findings=[FindingOut.model_validate(f) for f in findings],
    )


@router.post(
    "/analyses",
    response_model=AnalysisOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Csrf],
)
async def create_analysis(payload: AnalysisCreate, ctx: RepositoryMember) -> AnalysisRun:
    """Queue an analysis. Its progress arrives on the event stream."""
    return await AnalysisService(ctx.db, ctx.settings).create(
        ctx.repository,
        ctx.user.id,
        payload.kind,
        payload.target.model_dump(mode="json", exclude_none=True),
    )


@router.get("/analyses")
async def list_analyses(
    ctx: RepositoryViewer,
    kind: Kind,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[AnalysisSummary]:
    """Past analyses of one kind, newest first."""
    count = (
        select(func.count())
        .where(AnalysisFinding.run_id == AnalysisRun.id)
        .correlate(AnalysisRun)
        .scalar_subquery()
    )
    stmt = (
        select(AnalysisRun, count)
        .where(AnalysisRun.repository_id == ctx.repository.id, AnalysisRun.kind == kind)
        .order_by(AnalysisRun.created_at.desc())
        .limit(limit)
    )
    summaries = []
    for run, findings in await ctx.db.execute(stmt):
        data = AnalysisOut.model_validate(run).model_dump()
        data["target"].pop("diff", None)  # can be large; the detail view has it
        summaries.append(AnalysisSummary(**data, finding_count=findings))
    return summaries


@router.get("/analyses/{run_id}")
async def get_analysis(ctx: RepositoryViewer, run_id: uuid.UUID) -> AnalysisDetail:
    """An analysis with its result and findings."""
    run = await AnalysisService(ctx.db, ctx.settings).get(ctx.repository.id, run_id)
    return await _detail(ctx, run)


@router.post("/analyses/{run_id}/publish", dependencies=[Csrf])
async def publish_review(ctx: RepositoryAdmin, run_id: uuid.UUID) -> dict[str, str]:
    """Post a finished pull request review to GitHub."""
    service = AnalysisService(ctx.db, ctx.settings)
    run = await service.get(ctx.repository.id, run_id)
    return await service.publish_review(ctx.repository, run, ctx.user.id)


@router.patch("/findings/{finding_id}", response_model=FindingOut, dependencies=[Csrf])
async def update_finding(
    payload: FindingUpdate, ctx: RepositoryMember, finding_id: uuid.UUID
) -> AnalysisFinding:
    """Resolve, dismiss or reopen a finding."""
    finding = await AnalysisService(ctx.db, ctx.settings).finding(ctx.repository.id, finding_id)
    finding.status = payload.status
    return finding


@router.post(
    "/findings/{finding_id}/investigate",
    response_model=FindingOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Csrf],
)
async def investigate_finding(ctx: RepositoryMember, finding_id: uuid.UUID) -> AnalysisFinding:
    """Let the agent check whether a finding is real."""
    service = AnalysisService(ctx.db, ctx.settings)
    finding = await service.finding(ctx.repository.id, finding_id)
    await service.request_investigation(ctx.repository, finding, ctx.user.id)
    return finding
