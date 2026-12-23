"""Health, liveness, and readiness API endpoints for application status verification."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.core.config import settings
from kontexa.core.health import ComponentHealth, check_component
from kontexa.core.metrics import metrics_registry
from kontexa.database.models import Job, WorkerHeartbeat
from kontexa.database.redis import check_redis_connection
from kontexa.database.session import check_database_connection, get_db

router = APIRouter(tags=["Health"])

WORKER_DELAY_SECONDS = 120
# Workers announce themselves every 15 seconds.
WORKER_PRESENCE_SECONDS = 60


class LivenessResponse(BaseModel):
    """Schema representing the process liveness state without external dependency checks."""

    status: Literal["ok"] = Field(
        default="ok", description="Process liveness indicator", json_schema_extra={"example": "ok"}
    )
    service: str = Field(
        description="Stable service identifier", json_schema_extra={"example": "kontexa"}
    )
    version: str = Field(
        description="Backend application version", json_schema_extra={"example": "0.1.0"}
    )


class DependencyHealthResponse(BaseModel):
    """Schema representing the availability and latency of one dependency."""

    status: Literal["ok", "unavailable"]
    latency_ms: float = Field(ge=0)


class HealthResponse(BaseModel):
    """Schema representing the backend's readiness and dependency state."""

    status: Literal["ok", "degraded"] = Field(
        description="Overall backend readiness status", json_schema_extra={"example": "ok"}
    )
    service: str = Field(
        description="Stable service identifier", json_schema_extra={"example": "kontexa"}
    )
    environment: str = Field(
        description="Execution environment", json_schema_extra={"example": "development"}
    )
    version: str = Field(
        description="Backend application version", json_schema_extra={"example": "0.1.0"}
    )
    timestamp: datetime = Field(description="UTC timestamp for this readiness evaluation")
    dependencies: dict[str, DependencyHealthResponse] = Field(
        description="Availability and latency for required backend dependencies"
    )


@router.get(
    "/live",
    response_model=LivenessResponse,
    summary="Application liveness probe",
    description="Fast process-level liveness probe without probing external dependencies.",
)
@router.get(
    "/api/v1/live",
    response_model=LivenessResponse,
    summary="API v1 liveness probe",
    description="Fast process-level liveness probe without probing external dependencies.",
)
async def liveness_check() -> LivenessResponse:
    """Return process liveness state to container orchestrators."""
    return LivenessResponse(
        status="ok",
        service="kontexa",
        version=settings.app_version,
    )


@router.get(
    "/ready",
    response_model=HealthResponse,
    responses={
        503: {"model": HealthResponse, "description": "A required dependency is unavailable"}
    },
    summary="Application readiness probe",
    description="Evaluates whether PostgreSQL and Redis are ready to serve incoming traffic.",
)
@router.get(
    "/api/v1/ready",
    response_model=HealthResponse,
    responses={
        503: {"model": HealthResponse, "description": "A required dependency is unavailable"}
    },
    summary="API v1 readiness probe",
    description="Evaluates whether PostgreSQL and Redis are ready to serve incoming traffic.",
)
@router.get(
    "/health",
    response_model=HealthResponse,
    responses={
        503: {"model": HealthResponse, "description": "A required dependency is unavailable"}
    },
    summary="Application health and readiness check",
)
@router.get(
    "/api/v1/health",
    response_model=HealthResponse,
    responses={
        503: {"model": HealthResponse, "description": "A required dependency is unavailable"}
    },
    summary="API v1 health and readiness check",
)
@router.head("/health", include_in_schema=False)
@router.head("/api/v1/health", include_in_schema=False)
async def health_check(response: Response) -> HealthResponse:
    """Report backend readiness with live PostgreSQL and Redis dependency checks."""
    database, redis = await asyncio.gather(
        check_component("database", check_database_connection),
        check_component("redis", check_redis_connection),
    )
    dependencies = {"database": database, "redis": redis}
    is_ready = all(component.status == "ok" for component in dependencies.values())

    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if is_ready else "degraded",
        service="kontexa",
        environment=settings.app_env,
        version=settings.app_version,
        timestamp=datetime.now(UTC),
        dependencies={name: _to_response(component) for name, component in dependencies.items()},
    )


def _to_response(component: ComponentHealth) -> DependencyHealthResponse:
    """Translate an internal component check result into the public response schema."""
    return DependencyHealthResponse(status=component.status, latency_ms=component.latency_ms)


class WorkerHealth(BaseModel):
    """State of the job queue. A growing wait means that no worker is processing jobs."""

    status: Literal["ok", "delayed", "no_workers"]
    workers: int = Field(description="Worker processes seen in the last minute")
    queued: int
    running: int
    oldest_wait_seconds: int


@router.get("/worker/health", summary="Background job queue health")
async def worker_health_check(db: Annotated[AsyncSession, Depends(get_db)]) -> WorkerHealth:
    """Report how many jobs wait and for how long."""
    now = datetime.now(UTC)
    due = (Job.status == "queued") & (Job.run_after <= now)
    queued, running, oldest = (
        await db.execute(
            select(
                func.count().filter(due),
                func.count().filter(Job.status == "running"),
                func.min(Job.run_after).filter(due),
            )
        )
    ).one()
    wait = int((now - oldest).total_seconds()) if oldest else 0
    seen = WorkerHeartbeat.seen_at > now - timedelta(seconds=WORKER_PRESENCE_SECONDS)
    workers = (await db.execute(select(func.count()).where(seen))).scalar_one()
    state: Literal["ok", "delayed", "no_workers"] = (
        "no_workers" if workers == 0 else "delayed" if wait > WORKER_DELAY_SECONDS else "ok"
    )
    return WorkerHealth(
        status=state,
        workers=workers,
        queued=queued,
        running=running,
        oldest_wait_seconds=wait,
    )


@router.get(
    "/metrics",
    summary="Prometheus metrics endpoint",
    description="Exposes application counters and latency summaries in Prometheus text format.",
)
async def prometheus_metrics() -> Response:
    """Return Prometheus text exposition metrics."""
    return Response(
        content=metrics_registry.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
