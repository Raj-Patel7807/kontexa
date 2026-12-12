# Backend API and worker image. Build from the repository root.
# Stage 1 resolves locked runtime dependencies with uv; stage 2 is a slim, non-root runtime.
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.12.1 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /app/backend

# Dependencies first so they are cached independently of source changes.
COPY backend/pyproject.toml backend/uv.lock backend/README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/src ./src
RUN uv sync --frozen --no-dev --no-editable


FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH" \
    FORWARDED_ALLOW_IPS=127.0.0.1

RUN groupadd --system --gid 1001 kontexa \
    && useradd --system --uid 1001 --gid kontexa --home-dir /app/backend kontexa

WORKDIR /app/backend

COPY --from=builder /opt/venv /opt/venv
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./

# The local storage adapter writes uploads here; the directory must be writable by the app user.
RUN mkdir -p data/uploads && chown -R kontexa:kontexa data

USER kontexa

EXPOSE 8000

# uvicorn runs as PID 1 so SIGTERM reaches it directly. FORWARDED_ALLOW_IPS (read by uvicorn)
# must be set to the platform proxy addresses so client IPs, and rate limits, are per user.
# The worker uses this image with: python -m kontexa.worker.main
# Migrations: alembic upgrade head
CMD ["uvicorn", "kontexa.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-graceful-shutdown", "25"]
