"""Pydantic schemas for RAG retrieval, citations, and grounded answer generation."""

import uuid
from typing import Any

from pydantic import BaseModel, Field


class ChunkCitation(BaseModel):
    """Citation linking a grounded response directly to a source document chunk."""

    document_id: uuid.UUID = Field(description="Unique identifier of the source document")
    document_title: str = Field(description="Title or original filename of the document")
    chunk_index: int = Field(description="Index of the referenced chunk within the document")
    similarity_score: float = Field(
        description="Hybrid ranking score combining vector and lexical similarity"
    )
    snippet: str = Field(description="Verbatim excerpt from the retrieved source chunk")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Source provenance metadata (filename, storage path, etc.)",
    )


class RetrievalDiagnostics(BaseModel):
    """Observability metadata capturing retrieval mechanics and performance."""

    query: str = Field(description="Search query executed against the index")
    vector_hits: int = Field(description="Number of candidates returned by pgvector search")
    lexical_hits: int = Field(
        description="Number of candidates returned by lexical full-text search"
    )
    merged_hits: int = Field(description="Total deduplicated candidate count before cutoff")
    applied_cutoff_score: float = Field(
        description="Minimum hybrid score threshold applied to filter noise"
    )
    context_tokens_used: int = Field(
        description="Estimated token count consumed by retrieved context"
    )
    is_grounded: bool = Field(
        description="Indicates whether confident evidence was retrieved to ground the answer"
    )


class RAGQueryRequest(BaseModel):
    """Request payload for semantic retrieval or grounded Q&A."""

    query: str = Field(
        min_length=1, max_length=2000, description="Natural language question or search prompt"
    )
    top_k: int = Field(default=5, ge=1, le=20, description="Maximum number of chunks to retrieve")
    min_score: float = Field(
        default=0.15, ge=0.0, le=1.0, description="Minimum hybrid ranking threshold"
    )
    max_context_chars: int = Field(
        default=8000, ge=500, le=32000, description="Character ceiling for assembled context"
    )
    include_diagnostics: bool = Field(
        default=True, description="Whether to include search mechanics diagnostics in the response"
    )


class RAGRetrievalResponse(BaseModel):
    """Standalone retrieval response containing ranked chunk citations and diagnostics."""

    query: str
    citations: list[ChunkCitation] = Field(default_factory=list)
    diagnostics: RetrievalDiagnostics


class RAGAnswerResponse(BaseModel):
    """Full grounded answer response complete with synthesized text, citations, and diagnostics."""

    query: str
    answer: str = Field(description="Synthesized grounded answer citing retrieved sources")
    citations: list[ChunkCitation] = Field(
        default_factory=list, description="Ordered list of evidence chunks supporting the answer"
    )
    diagnostics: RetrievalDiagnostics
