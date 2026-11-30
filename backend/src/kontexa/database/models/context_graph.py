"""Normalized context graph models connecting cross-tool engineering artifacts.

Supports:
- Node entities: repository, commit, pull_request, issue, document, message, incident, deployment.
- Directed edge relationships: resolves, implements, mentions, documents, triggered_by, deploys.
- Full provenance, workspace scoping, access permissions, timestamps, and sync cursors.
"""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    TIMESTAMP,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kontexa.database.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from kontexa.database.session import Base


class ContextNodeType(enum.StrEnum):
    """Normalized artifact classifications across tools."""

    REPOSITORY = "repository"
    COMMIT = "commit"
    PULL_REQUEST = "pull_request"
    ISSUE = "issue"
    DOCUMENT = "document"
    MESSAGE = "message"
    INCIDENT = "incident"
    DEPLOYMENT = "deployment"


class ContextRelationType(enum.StrEnum):
    """Semantic directed relationships between context nodes."""

    RESOLVES = "resolves"
    IMPLEMENTS = "implements"
    MENTIONS = "mentions"
    DOCUMENTS = "documents"
    TRIGGERED_BY = "triggered_by"
    DEPLOYS = "deploys"
    DEPENDS_ON = "depends_on"
    PARENT_OF = "parent_of"


class ContextNode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A normalized artifact node in the engineering context graph."""

    __tablename__ = "context_nodes"
    __table_args__ = (
        Index("idx_context_nodes_workspace", "workspace_id"),
        Index("idx_context_nodes_project", "project_id"),
        Index("idx_context_nodes_source_lookup", "provider", "node_type", "source_id"),
        UniqueConstraint(
            "workspace_id",
            "provider",
            "node_type",
            "source_id",
            name="uq_context_nodes_workspace_source",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=True,
    )

    # Provider and classification
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    node_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)

    # Content & presentation
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    # Operational & provenance metadata
    sync_cursor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    required_permission: Mapped[str] = mapped_column(String(50), nullable=False, default="viewer")
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )

    # Relationships
    outgoing_edges: Mapped[list["ContextEdge"]] = relationship(
        "ContextEdge",
        foreign_keys="ContextEdge.source_node_id",
        cascade="all, delete-orphan",
        back_populates="source_node",
    )
    incoming_edges: Mapped[list["ContextEdge"]] = relationship(
        "ContextEdge",
        foreign_keys="ContextEdge.target_node_id",
        cascade="all, delete-orphan",
        back_populates="target_node",
    )


class ContextEdge(UUIDPrimaryKeyMixin, Base):
    """A semantic relationship between two context nodes with explainability."""

    __tablename__ = "context_edges"
    __table_args__ = (
        Index("idx_context_edges_workspace", "workspace_id"),
        Index("idx_context_edges_relation", "relation_type"),
        UniqueConstraint(
            "source_node_id",
            "target_node_id",
            "relation_type",
            name="uq_context_edges_source_target_rel",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    source_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("context_nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    target_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("context_nodes.id", ondelete="CASCADE"),
        nullable=False,
    )

    relation_type: Mapped[str] = mapped_column(String(50), nullable=False)
    confidence: Mapped[float] = mapped_column(nullable=False, default=1.0)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    # Edge associations
    source_node: Mapped["ContextNode"] = relationship(
        "ContextNode", foreign_keys=[source_node_id], back_populates="outgoing_edges"
    )
    target_node: Mapped["ContextNode"] = relationship(
        "ContextNode", foreign_keys=[target_node_id], back_populates="incoming_edges"
    )
