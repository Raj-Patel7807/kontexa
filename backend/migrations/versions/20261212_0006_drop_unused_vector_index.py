"""Drop the L2 IVFFlat index that cosine retrieval could never use.

Retrieval orders by cosine distance (``<=>``) inside one workspace and project. An index built
with ``vector_l2_ops`` is ignored for that operator, and an IVFFlat index created on an empty
table keeps untrained lists. Search therefore runs as an exact scan, which is also the only
plan that never drops a tenant's results to an approximate post-filter. Add an HNSW
``vector_cosine_ops`` index with iterative scans when chunk volume needs it.

Revision ID: 20261212_0006
Revises: 20261212_0005
Create Date: 2026-12-12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261212_0006"
down_revision: str | None = "20261212_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Remove the unused vector index."""
    op.execute("DROP INDEX IF EXISTS idx_chunks_embedding")


def downgrade() -> None:
    """Restore the original index definition."""
    op.execute(
        "CREATE INDEX idx_chunks_embedding ON document_chunks "
        "USING ivfflat (embedding vector_l2_ops) WITH (lists = 100)"
    )
