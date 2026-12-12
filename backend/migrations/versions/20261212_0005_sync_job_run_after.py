"""Add sync_jobs.run_after so the worker can delay retries with backoff.

Revision ID: 20261212_0005
Revises: 20261130_0004
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261212_0005"
down_revision: str | None = "20261130_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the retry-delay column and an index matching the worker's claim query."""
    op.add_column(
        "sync_jobs",
        sa.Column("run_after", sa.TIMESTAMP(timezone=True), nullable=True),
    )
    op.create_index("idx_sync_jobs_claim", "sync_jobs", ["status", "run_after", "created_at"])


def downgrade() -> None:
    """Remove the retry-delay column and its index."""
    op.drop_index("idx_sync_jobs_claim", table_name="sync_jobs")
    op.drop_column("sync_jobs", "run_after")
