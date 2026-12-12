"""Hybrid retrieval engine combining pgvector cosine similarity and PostgreSQL full-text search."""

import logging
import re
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import EmbeddingRequest
from kontexa.database.models.documents import Document, DocumentChunk, DocumentVersion
from kontexa.schemas.rag import ChunkCitation, RetrievalDiagnostics

logger = logging.getLogger(__name__)


@dataclass
class ScoredChunk:
    """Internal container for a candidate chunk with its combined hybrid score."""

    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    metadata: dict[str, Any]
    vector_score: float = 0.0
    lexical_score: float = 0.0
    hybrid_score: float = 0.0


def reciprocal_rank_fusion(
    vector_candidates: list[tuple[uuid.UUID, int, float]],
    lexical_candidates: list[tuple[uuid.UUID, int, float]],
    k: int = 60,
    vector_weight: float = 0.6,
    lexical_weight: float = 0.4,
) -> dict[tuple[uuid.UUID, int], float]:
    """Compute Reciprocal Rank Fusion (RRF) scores across vector and lexical rankings.

    RRF formula: Score(d) = sum(weight / (k + rank)), divided by the best attainable score so
    that a chunk ranked first by both searches scores 1.0. Without that scaling the maximum is
    1 / (k + 1), and any ``min_score`` above it rejects every chunk.
    """
    rrf_scores: dict[tuple[uuid.UUID, int], float] = {}

    for rank, (doc_id, chunk_idx, _) in enumerate(vector_candidates, start=1):
        key = (doc_id, chunk_idx)
        rrf_scores[key] = rrf_scores.get(key, 0.0) + (vector_weight / (k + rank))

    for rank, (doc_id, chunk_idx, _) in enumerate(lexical_candidates, start=1):
        key = (doc_id, chunk_idx)
        rrf_scores[key] = rrf_scores.get(key, 0.0) + (lexical_weight / (k + rank))

    best_possible = (vector_weight + lexical_weight) / (k + 1)
    return {key: score / best_possible for key, score in rrf_scores.items()}


class HybridSearchEngine:
    """Orchestrates pgvector semantic search and PostgreSQL full-text search with tenant scoping."""

    def __init__(
        self,
        db: AsyncSession,
        ai_gateway: AIGateway | None = None,
    ) -> None:
        self.db = db
        self.ai_gateway = ai_gateway or AIGateway()

    async def search(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        query: str,
        top_k: int = 5,
        min_score: float = 0.0,
        max_context_chars: int = 8000,
    ) -> tuple[list[ChunkCitation], RetrievalDiagnostics]:
        """Execute hybrid search scoped strictly to the given workspace and project.

        Tenancy isolation is guaranteed by joining chunks to documents with explicit
        Document.workspace_id and Document.project_id filters before candidate scoring.
        """
        clean_query = query.strip()
        if not clean_query:
            diagnostics = RetrievalDiagnostics(
                query=query,
                vector_hits=0,
                lexical_hits=0,
                merged_hits=0,
                applied_cutoff_score=min_score,
                context_tokens_used=0,
                is_grounded=False,
            )
            return [], diagnostics

        # 1. Generate query embedding vector
        embedding_req = EmbeddingRequest(texts=[clean_query])
        embedding_res = await self.ai_gateway.generate_embeddings(embedding_req)
        query_vector = embedding_res.embeddings[0] if embedding_res.embeddings else None

        # 2. Vector search (pgvector cosine distance)
        vector_candidates: list[tuple[uuid.UUID, int, float]] = []
        if query_vector:
            # Note: cosine_distance is 1 - cosine_similarity.
            # We map distance to similarity: similarity = 1.0 - distance
            vector_stmt = (
                select(
                    Document.id.label("doc_id"),
                    DocumentChunk.chunk_index,
                    (1.0 - DocumentChunk.embedding.cosine_distance(query_vector)).label("sim"),
                )
                .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
                .join(Document, DocumentVersion.document_id == Document.id)
                .where(
                    Document.workspace_id == workspace_id,
                    Document.project_id == project_id,
                    DocumentChunk.embedding.is_not(None),
                )
                .order_by(DocumentChunk.embedding.cosine_distance(query_vector))
                .limit(top_k * 3)
            )
            try:
                vector_res = await self.db.execute(vector_stmt)
                for row in vector_res:
                    vector_candidates.append((row[0], row[1], float(row[2]) if row[2] else 0.0))
            except Exception as e:
                logger.warning("Vector search query failed or pgvector extension unindexed: %s", e)

        # 3. Lexical search (PostgreSQL plainto_tsquery on document chunk content)
        lexical_candidates: list[tuple[uuid.UUID, int, float]] = []
        # Extract alphanumeric words for safe tsquery construction
        search_words = re.findall(r"\w+", clean_query)
        if search_words:
            lexical_stmt = (
                select(
                    Document.id.label("doc_id"),
                    DocumentChunk.chunk_index,
                    func.ts_rank(
                        func.to_tsvector("english", DocumentChunk.content),
                        func.plainto_tsquery("english", clean_query),
                    ).label("rank"),
                )
                .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
                .join(Document, DocumentVersion.document_id == Document.id)
                .where(
                    Document.workspace_id == workspace_id,
                    Document.project_id == project_id,
                    func.to_tsvector("english", DocumentChunk.content).op("@@")(
                        func.plainto_tsquery("english", clean_query)
                    ),
                )
                .order_by(desc("rank"))
                .limit(top_k * 3)
            )
            try:
                lexical_res = await self.db.execute(lexical_stmt)
                for row in lexical_res:
                    lexical_candidates.append((row[0], row[1], float(row[2]) if row[2] else 0.0))
            except Exception as e:
                # In mock/test environments without full-text indexes, fallback to ILIKE
                logger.debug("tsvector search failed (%s), using substring fallback", e)
                like_conditions = [
                    DocumentChunk.content.ilike(f"%{word}%") for word in search_words[:5]
                ]
                fallback_stmt = (
                    select(
                        Document.id.label("doc_id"),
                        DocumentChunk.chunk_index,
                    )
                    .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
                    .join(Document, DocumentVersion.document_id == Document.id)
                    .where(
                        Document.workspace_id == workspace_id,
                        Document.project_id == project_id,
                        or_(*like_conditions),
                    )
                    .limit(top_k * 3)
                )
                try:
                    fallback_res = await self.db.execute(fallback_stmt)
                    for idx, row in enumerate(fallback_res):
                        # Decreasing synthetic rank
                        lexical_candidates.append((row[0], row[1], 1.0 / (idx + 1)))
                except Exception as sub_err:
                    logger.warning("Lexical fallback search failed: %s", sub_err)

        # 4. Rank Fusion
        rrf_ranks = reciprocal_rank_fusion(vector_candidates, lexical_candidates)

        # 5. Fetch chunk contents and document titles for top candidates
        merged_keys = sorted(rrf_ranks.keys(), key=lambda k: rrf_ranks[k], reverse=True)[
            : top_k * 2
        ]

        if not merged_keys:
            diagnostics = RetrievalDiagnostics(
                query=query,
                vector_hits=len(vector_candidates),
                lexical_hits=len(lexical_candidates),
                merged_hits=0,
                applied_cutoff_score=min_score,
                context_tokens_used=0,
                is_grounded=False,
            )
            return [], diagnostics

        # Query chunk details
        doc_ids = list({k[0] for k in merged_keys})
        chunks_stmt = (
            select(
                Document.id.label("doc_id"),
                Document.title,
                Document.metadata_.label("doc_metadata"),
                DocumentChunk.chunk_index,
                DocumentChunk.content,
            )
            .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
            .join(Document, DocumentVersion.document_id == Document.id)
            .where(
                Document.id.in_(doc_ids),
                Document.workspace_id == workspace_id,
                Document.project_id == project_id,
            )
        )
        chunks_res = await self.db.execute(chunks_stmt)

        chunk_lookup: dict[tuple[uuid.UUID, int], dict[str, Any]] = {}
        for row in chunks_res:
            key = (row[0], row[3])
            chunk_lookup[key] = {
                "doc_id": row[0],
                "title": row[1] or "Untitled Document",
                "metadata": row[2] or {},
                "chunk_index": row[3],
                "content": row[4],
            }

        # 6. Assemble citations with budget cutoff
        citations: list[ChunkCitation] = []
        total_chars = 0

        for key in merged_keys:
            if key not in chunk_lookup:
                continue
            data = chunk_lookup[key]
            score = rrf_ranks[key]

            if score < min_score:
                continue

            content = data["content"]
            if total_chars + len(content) > max_context_chars and citations:
                break

            total_chars += len(content)
            citations.append(
                ChunkCitation(
                    document_id=data["doc_id"],
                    document_title=data["title"],
                    chunk_index=data["chunk_index"],
                    similarity_score=round(score, 4),
                    snippet=content[:300] + ("..." if len(content) > 300 else ""),
                    metadata=data["metadata"],
                )
            )
            if len(citations) >= top_k:
                break

        context_tokens = round(total_chars / 4.0)
        is_grounded = len(citations) > 0

        diagnostics = RetrievalDiagnostics(
            query=query,
            vector_hits=len(vector_candidates),
            lexical_hits=len(lexical_candidates),
            merged_hits=len(merged_keys),
            applied_cutoff_score=min_score,
            context_tokens_used=context_tokens,
            is_grounded=is_grounded,
        )

        return citations, diagnostics
