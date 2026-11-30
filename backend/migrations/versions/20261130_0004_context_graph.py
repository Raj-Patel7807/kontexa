"""Add normalized context graph tables for cross-tool correlation.

Revision ID: 20261130_0004
Revises: 20261125_0003
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0004"
down_revision: str | None = "20261125_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create context_nodes and context_edges tables for cross-tool context graph."""
    op.create_table(
        "context_nodes",
        sa.Column(
            "id",
            sa.UUID(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "workspace_id",
            sa.UUID(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "project_id",
            sa.UUID(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("node_type", sa.String(50), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("url", sa.String(1000), nullable=True),
        sa.Column("sync_cursor", sa.String(255), nullable=True),
        sa.Column("required_permission", sa.String(50), nullable=False, server_default="viewer"),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "workspace_id",
            "provider",
            "node_type",
            "source_id",
            name="uq_context_nodes_workspace_source",
        ),
    )
    op.create_index("idx_context_nodes_workspace", "context_nodes", ["workspace_id"])
    op.create_index("idx_context_nodes_project", "context_nodes", ["project_id"])
    op.create_index(
        "idx_context_nodes_source_lookup",
        "context_nodes",
        ["provider", "node_type", "source_id"],
    )

    op.create_table(
        "context_edges",
        sa.Column(
            "id",
            sa.UUID(),
            primary_key=True,
            nullable=False,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "workspace_id",
            sa.UUID(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_node_id",
            sa.UUID(),
            sa.ForeignKey("context_nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_node_id",
            sa.UUID(),
            sa.ForeignKey("context_nodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("relation_type", sa.String(50), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "source_node_id",
            "target_node_id",
            "relation_type",
            name="uq_context_edges_source_target_rel",
        ),
    )
    op.create_index("idx_context_edges_workspace", "context_edges", ["workspace_id"])
    op.create_index("idx_context_edges_relation", "context_edges", ["relation_type"])


def downgrade() -> None:
    """Drop context graph tables."""
    op.drop_table("context_edges")
    op.drop_table("context_nodes")
