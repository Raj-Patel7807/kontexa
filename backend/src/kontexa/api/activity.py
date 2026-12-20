"""Workspace dashboard, live events, AI usage and AI provider status."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select

from kontexa.api.deps import Gateway, WorkspaceViewer, get_current_user
from kontexa.api.sse import sse_message, sse_response
from kontexa.core.config import Settings
from kontexa.database.models import (
    AIUsage,
    AnalysisFinding,
    AnalysisRun,
    Event,
    Repository,
    Task,
)
from kontexa.database.session import AsyncSessionLocal

router = APIRouter(tags=["Activity"])

POLL_SECONDS = 1.5
KEEPALIVE_SECONDS = 20
# Reconnect now and then, so a revoked session or membership ends its stream.
MAX_STREAM_SECONDS = 600


class EventOut(BaseModel):
    id: int
    type: str
    message: str
    repository_id: str | None
    task_id: str | None
    data: dict
    created_at: datetime


class Overview(BaseModel):
    """Numbers for the dashboard."""

    repositories: int
    symbols: int
    open_findings: dict[str, int]
    tasks: dict[str, int]
    analyses_30d: int
    recent: list[EventOut]


class UsageRow(BaseModel):
    purpose: str
    model: str
    requests: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float


class AIStatus(BaseModel):
    """Which provider answers. `demo` means the built-in offline provider is in use."""

    provider: str
    chat_model: str
    embedding_model: str
    demo: bool
    sandbox: bool


def _event_out(event: Event) -> EventOut:
    return EventOut(
        id=event.id,
        type=event.type,
        message=event.message,
        repository_id=str(event.repository_id) if event.repository_id else None,
        task_id=str(event.task_id) if event.task_id else None,
        data=event.data,
        created_at=event.created_at,
    )


@router.get("/ai/status", dependencies=[Depends(get_current_user)])
async def ai_status(request: Request, gateway: Gateway) -> AIStatus:
    """Configured AI provider and whether tests can run."""
    settings: Settings = request.app.state.settings
    demo = settings.ai_default_provider == "mock"
    return AIStatus(
        provider=settings.ai_default_provider,
        chat_model="offline demo" if demo else settings.ai_default_chat_model,
        embedding_model=gateway.embedding_model,
        demo=demo,
        sandbox=settings.sandbox_mode == "docker",
    )


@router.get("/workspaces/{workspace_id}/overview")
async def overview(ctx: WorkspaceViewer) -> Overview:
    """Counts and recent activity."""
    ws = ctx.workspace_id
    repos, symbols = (
        await ctx.db.execute(
            select(func.count(), func.coalesce(func.sum(Repository.symbol_count), 0)).where(
                Repository.workspace_id == ws
            )
        )
    ).one()
    findings = await ctx.db.execute(
        select(AnalysisFinding.severity, func.count())
        .join(Repository, Repository.id == AnalysisFinding.repository_id)
        .where(Repository.workspace_id == ws, AnalysisFinding.status == "open")
        .group_by(AnalysisFinding.severity)
    )
    tasks = await ctx.db.execute(
        select(Task.status, func.count()).where(Task.workspace_id == ws).group_by(Task.status)
    )
    analyses = select(func.count()).where(
        AnalysisRun.repository_id == Repository.id,
        Repository.workspace_id == ws,
        AnalysisRun.created_at > datetime.now(UTC) - timedelta(days=30),
    )
    recent = await ctx.db.execute(
        select(Event)
        .where(
            Event.workspace_id == ws,
            Event.type.in_(
                ["repository.indexed", "repository.failed", "task.status", "analysis.updated"]
            ),
        )
        .order_by(Event.id.desc())
        .limit(15)
    )
    return Overview(
        repositories=repos,
        symbols=symbols,
        open_findings={severity: count for severity, count in findings},  # noqa: C416
        tasks={status: count for status, count in tasks},  # noqa: C416
        analyses_30d=(await ctx.db.execute(analyses)).scalar_one(),
        recent=[_event_out(e) for e in recent.scalars()],
    )


@router.get("/workspaces/{workspace_id}/usage")
async def usage(
    ctx: WorkspaceViewer, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> list[UsageRow]:
    """AI tokens and estimated cost by purpose and model."""
    stmt = (
        select(
            AIUsage.purpose,
            AIUsage.model,
            func.count(),
            func.sum(AIUsage.prompt_tokens),
            func.sum(AIUsage.completion_tokens),
            func.sum(AIUsage.cost_usd),
        )
        .where(
            AIUsage.workspace_id == ctx.workspace_id,
            AIUsage.created_at > datetime.now(UTC) - timedelta(days=days),
        )
        .group_by(AIUsage.purpose, AIUsage.model)
        .order_by(func.sum(AIUsage.cost_usd).desc())
    )
    names = list(UsageRow.model_fields)
    return [UsageRow(**dict(zip(names, row, strict=True))) for row in await ctx.db.execute(stmt)]


@router.get("/workspaces/{workspace_id}/events")
async def stream_events(
    ctx: WorkspaceViewer,
    request: Request,
    last_event_id: Annotated[str | None, Header()] = None,
    after: Annotated[int | None, Query(ge=0)] = None,
) -> StreamingResponse:
    """Live updates. Browsers resume with Last-Event-ID, so nothing is missed on reconnect."""
    workspace_id = ctx.workspace_id
    if last_event_id and last_event_id.isdigit():
        cursor = int(last_event_id)
    elif after is not None:
        cursor = after
    else:
        latest = select(func.coalesce(func.max(Event.id), 0)).where(
            Event.workspace_id == workspace_id
        )
        cursor = (await ctx.db.execute(latest)).scalar_one()
    # The stream can last minutes, so give the request's connection back to the pool.
    await ctx.db.commit()

    async def events() -> AsyncIterator[str]:
        position = cursor
        yield sse_message("ready", {"cursor": position})
        loop = asyncio.get_running_loop()
        started = last_sent = loop.time()
        while loop.time() - started < MAX_STREAM_SECONDS:
            if await request.is_disconnected():
                return
            async with AsyncSessionLocal() as db:
                stmt = (
                    select(Event)
                    .where(Event.workspace_id == workspace_id, Event.id > position)
                    .order_by(Event.id)
                    .limit(200)
                )
                rows = (await db.execute(stmt)).scalars().all()
            for row in rows:
                position = row.id
                yield sse_message("update", _event_out(row).model_dump(), row.id)
            now = loop.time()
            if rows:
                last_sent = now
            elif now - last_sent > KEEPALIVE_SECONDS:
                last_sent = now
                yield ": keep-alive\n\n"
            await asyncio.sleep(POLL_SECONDS)

    return sse_response(events())
