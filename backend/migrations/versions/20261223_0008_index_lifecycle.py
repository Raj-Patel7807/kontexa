"""Index progress, stoppable index runs and worker presence.

Revision ID: 20261223_0008
Revises: 20261220_0007
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261223_0008"
down_revision: str | None = "20261220_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "repositories",
        sa.Column(
            "index_progress",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.execute("UPDATE repositories SET index_status = 'queued' WHERE index_status = 'pending'")
    op.create_table(
        "worker_heartbeats",
        sa.Column("worker_id", sa.String(length=100), nullable=False),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("seen_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("concurrency", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("worker_id"),
    )


def downgrade() -> None:
    op.drop_table("worker_heartbeats")
    op.execute("UPDATE repositories SET index_status = 'pending' WHERE index_status = 'queued'")
    op.execute(
        "UPDATE repositories SET index_status = 'failed', index_error = 'Indexing was stopped.' "
        "WHERE index_status IN ('cancelling', 'cancelled')"
    )
    op.drop_column("repositories", "index_progress")
