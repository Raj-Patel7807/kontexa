"""Pydantic boundary schemas for normalized cross-tool context graph."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ContextNodeResponse(BaseModel):
    """Normalized artifact node representation."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    provider: str
    node_type: str
    source_id: str
    title: str
    summary: str | None = None
    url: str | None = None
    sync_cursor: str | None = None
    required_permission: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ContextEdgeResponse(BaseModel):
    """Semantic directed relationship between two context nodes."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_node_id: uuid.UUID
    target_node_id: uuid.UUID
    relation_type: str
    confidence: float
    explanation: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    target_node: ContextNodeResponse | None = None
    source_node: ContextNodeResponse | None = None


class ContextNodeWithRelationsResponse(ContextNodeResponse):
    """Artifact node enriched with incoming and outgoing graph edges."""

    outgoing_relations: list[ContextEdgeResponse] = Field(default_factory=list)
    incoming_relations: list[ContextEdgeResponse] = Field(default_factory=list)


class CrossSourceQueryRequest(BaseModel):
    """Input query to search and correlate artifacts across GitHub and Linear."""

    query: str = Field(min_length=1, max_length=500, description="Search terms or question")
    project_id: uuid.UUID | None = Field(default=None, description="Optional project filter")
    node_types: list[str] | None = Field(
        default=None, description="Filter specific node types (e.g. issue, pull_request, commit)"
    )
    limit: int = Field(default=10, ge=1, le=50)


class CrossSourceCitation(BaseModel):
    """Retrievable evidence citation from a connected source with provenance."""

    source_id: str
    provider: str
    node_type: str
    title: str
    url: str | None = None
    snippet: str
    relation_to_query: str


class CrossSourceQueryResponse(BaseModel):
    """Answer synthesized from multiple engineering tools with cross-source citations."""

    query: str
    synthesized_answer: str
    is_grounded: bool
    sources_cited: list[CrossSourceCitation]
    correlated_graph: list[ContextEdgeResponse]
