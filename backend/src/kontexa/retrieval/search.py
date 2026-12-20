"""Find the code that answers a question.

Several rankings are fused: vector similarity, full-text match, symbols and files named in the
query, and the call-graph neighbours of the best hits. A feature-based reranker then orders the
candidates.
"""

import hashlib
import json
import logging
import re
import uuid
from dataclasses import asdict, dataclass, field

from redis.exceptions import RedisError
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.exceptions import AIProviderError
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.codeintel.chunker import identifier_tokens
from kontexa.database.models import CodeChunk, CodeEdge, CodeSymbol, Repository, RepositoryFile
from kontexa.database.redis import redis_client

logger = logging.getLogger(__name__)

RRF_K = 60
LEG_LIMIT = 40
CACHE_SECONDS = 600
_WEIGHTS = {"vector": 1.0, "lexical": 1.0, "exact": 1.6, "graph": 0.5}
# snake_case, camelCase, dotted names, calls and `quoted` words are meant as code.
_IDENTIFIER = re.compile(
    r"`([\w.]+)`|\b(\w+_\w+|[a-z]+[A-Z]\w*|[A-Z]\w*[a-z]\w*[A-Z]\w*|\w+(?=\())"
)
_PATH = re.compile(r"[\w./-]+\.[A-Za-z]{1,6}\b")
_OVERVIEW = re.compile(
    r"\b(overview|architecture|what (is|does) (this|the) (project|repo\w*|app\w*|codebase)|"
    r"tech stack|getting started|how is (this|the) \w+ (organi[sz]ed|structured))\b",
    re.IGNORECASE,
)
_STOPWORDS = frozenset(
    "a an and any are as at be but by can code do does explain file find for from function get "
    "has have how i if in into is it its me my of on or please show tell that the their there "
    "these this to used uses using was we what when where which who why will with work works "
    "would you your".split()
)


@dataclass
class Evidence:
    """A code excerpt and why it was selected."""

    chunk_id: str
    path: str
    language: str
    start_line: int
    end_line: int
    symbol: str | None
    content: str
    score: float = 0.0
    reasons: list[str] = field(default_factory=list)


@dataclass
class SearchResult:
    """`degraded` is set when vector search was unavailable and only keywords were used."""

    evidence: list[Evidence]
    degraded: bool = False


def query_terms(query: str) -> list[str]:
    """Distinct search terms without filler words."""
    terms = (t for t in identifier_tokens(query) if len(t) > 1 and t not in _STOPWORDS)
    return list(dict.fromkeys(terms))[:24]


class CodeRetriever:
    """Hybrid search over the index of one repository."""

    def __init__(self, db: AsyncSession, gateway: AIGateway) -> None:
        self.db = db
        self.gateway = gateway

    async def search(
        self, repo: Repository, query: str, *, limit: int = 12, user_id: uuid.UUID | None = None
    ) -> SearchResult:
        """Return the best excerpts for a query, most relevant first."""
        key = self._cache_key(repo, query, limit)
        if cached := await self._read_cache(key):
            return cached

        terms = query_terms(query)
        legs: dict[str, list[uuid.UUID]] = {
            "exact": await self._exact(repo.id, query),
            "lexical": await self._lexical(repo.id, terms),
        }
        degraded = False
        try:
            legs["vector"] = await self._vector(repo, query, user_id)
        except AIProviderError as exc:
            logger.warning("Vector search unavailable: %s", exc.internal_message)
            degraded = True
        scores, reasons = _fuse(legs)
        best = sorted(scores, key=lambda c: scores[c], reverse=True)
        neighbours = await self._neighbours(repo.id, best[:5])
        # Neighbours only add context; being connected is no reason to rank a match higher.
        _add_leg(scores, reasons, "graph", [n for n in neighbours if n not in scores])

        candidates = await self._load(scores)
        for evidence, importance in candidates:
            chunk = uuid.UUID(evidence.chunk_id)
            evidence.reasons = reasons[chunk]
            evidence.score = _rerank_score(evidence, scores[chunk], terms, importance)
        ordered = sorted((e for e, _ in candidates), key=lambda e: e.score, reverse=True)
        result = SearchResult(_drop_overlaps(ordered)[:limit], degraded)
        if not degraded:
            await self._write_cache(key, result)
        return result

    async def _vector(
        self, repo: Repository, query: str, user_id: uuid.UUID | None
    ) -> list[uuid.UUID]:
        if repo.embedding_model != self.gateway.embedding_model:
            return []  # stored vectors belong to another model until the next index run
        usage = UsageContext(self.db, repo.workspace_id, user_id, "search")
        vector = (await self.gateway.generate_embeddings([query], usage)).embeddings[0]
        stmt = (
            select(CodeChunk.id)
            .where(CodeChunk.repository_id == repo.id, CodeChunk.embedding.is_not(None))
            .order_by(CodeChunk.embedding.cosine_distance(vector))
            .limit(LEG_LIMIT)
        )
        return list((await self.db.execute(stmt)).scalars())

    async def _lexical(self, repository_id: uuid.UUID, terms: list[str]) -> list[uuid.UUID]:
        if not terms:
            return []
        # Terms only contain word characters, so joining them cannot change the query syntax.
        query = func.to_tsquery("simple", " | ".join(terms))
        stmt = (
            select(CodeChunk.id)
            .where(
                CodeChunk.repository_id == repository_id, CodeChunk.search_vector.op("@@")(query)
            )
            .order_by(func.ts_rank_cd(CodeChunk.search_vector, query, 1).desc(), CodeChunk.id)
            .limit(LEG_LIMIT)
        )
        return list((await self.db.execute(stmt)).scalars())

    async def _exact(self, repository_id: uuid.UUID, query: str) -> list[uuid.UUID]:
        """Chunks of files and identifiers in the query, and the README for overview questions."""
        paths = [p.lower() for p in _PATH.findall(query)]
        if _OVERVIEW.search(query):
            paths += ["readme.md", "architecture.md"]
        found: list[uuid.UUID] = []
        if paths:
            path = func.lower(RepositoryFile.path)
            by_path: Select = (
                select(CodeChunk.id)
                .join(RepositoryFile, RepositoryFile.id == CodeChunk.file_id)
                .where(
                    CodeChunk.repository_id == repository_id,
                    or_(*(or_(path == p, path.endswith(f"/{p}", autoescape=True)) for p in paths)),
                )
                .order_by(func.length(RepositoryFile.path), CodeChunk.start_line)
                .limit(8)
            )
            found.extend((await self.db.execute(by_path)).scalars())
        named = [(quoted or bare).rsplit(".", 1)[-1] for quoted, bare in _IDENTIFIER.findall(query)]
        found.extend(await self._symbols(repository_id, named))
        return list(dict.fromkeys(found))

    async def _symbols(self, repository_id: uuid.UUID, names: list[str]) -> list[uuid.UUID]:
        """Chunks in which symbols with these names start."""
        if not names:
            return []
        stmt = (
            select(CodeChunk.id)
            .join(CodeSymbol, _chunk_of_symbol())
            .where(
                CodeSymbol.repository_id == repository_id,
                func.lower(CodeSymbol.name).in_([name.lower() for name in names]),
            )
            .order_by(func.length(CodeSymbol.name).desc(), CodeSymbol.importance.desc())
            .limit(LEG_LIMIT // 2)
        )
        return list(dict.fromkeys((await self.db.execute(stmt)).scalars()))

    async def _neighbours(
        self, repository_id: uuid.UUID, chunk_ids: list[uuid.UUID]
    ) -> list[uuid.UUID]:
        """Chunks of direct callers and callees of the given chunks' symbols."""
        if not chunk_ids:
            return []
        seeds = select(CodeChunk.symbol_id).where(
            CodeChunk.id.in_(chunk_ids), CodeChunk.symbol_id.is_not(None)
        )
        related = or_(
            and_(CodeEdge.source_symbol_id.in_(seeds), CodeSymbol.id == CodeEdge.target_symbol_id),
            and_(CodeEdge.target_symbol_id.in_(seeds), CodeSymbol.id == CodeEdge.source_symbol_id),
        )
        stmt = (
            select(CodeChunk.id)
            .select_from(CodeEdge)
            .join(CodeSymbol, related)
            .join(CodeChunk, _chunk_of_symbol())
            .where(CodeEdge.repository_id == repository_id, CodeEdge.confidence >= 0.5)
            .order_by(CodeEdge.confidence.desc(), CodeSymbol.importance.desc())
            .limit(10)
        )
        return list(dict.fromkeys((await self.db.execute(stmt)).scalars()))

    async def _load(self, scores: dict[uuid.UUID, float]) -> list[tuple[Evidence, float]]:
        stmt = (
            select(CodeChunk, RepositoryFile, CodeSymbol.qualified_name, CodeSymbol.importance)
            .join(RepositoryFile, RepositoryFile.id == CodeChunk.file_id)
            .outerjoin(CodeSymbol, CodeSymbol.id == CodeChunk.symbol_id)
            .where(CodeChunk.id.in_(scores))
        )
        return [
            (
                Evidence(
                    chunk_id=str(chunk.id),
                    path=file.path,
                    language=file.language,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    symbol=symbol,
                    content=chunk.content,
                ),
                importance or 0.0,
            )
            for chunk, file, symbol, importance in await self.db.execute(stmt)
        ]

    def _cache_key(self, repo: Repository, query: str, limit: int) -> str:
        digest = hashlib.sha256(" ".join(query.split()).encode()).hexdigest()
        return f"search:{repo.id}:{repo.index_version}:{limit}:{digest}"

    async def _read_cache(self, key: str) -> SearchResult | None:
        try:
            raw = await redis_client.get(key)
        except (RedisError, OSError):
            return None  # the cache is optional
        return SearchResult([Evidence(**item) for item in json.loads(raw)]) if raw else None

    async def _write_cache(self, key: str, result: SearchResult) -> None:
        try:
            payload = json.dumps([asdict(e) for e in result.evidence])
            await redis_client.set(key, payload, ex=CACHE_SECONDS)
        except (RedisError, OSError):
            logger.debug("Search result was not cached")


def _chunk_of_symbol():  # type: ignore[no-untyped-def]  # noqa: ANN202
    """Join condition: the chunk in which a symbol starts."""
    return and_(
        CodeChunk.file_id == CodeSymbol.file_id,
        CodeChunk.start_line <= CodeSymbol.start_line,
        CodeChunk.end_line >= CodeSymbol.start_line,
    )


def _add_leg(
    scores: dict[uuid.UUID, float],
    reasons: dict[uuid.UUID, list[str]],
    name: str,
    ranking: list[uuid.UUID],
) -> None:
    for position, chunk in enumerate(ranking):
        scores[chunk] = scores.get(chunk, 0.0) + _WEIGHTS[name] / (RRF_K + position + 1)
        reasons.setdefault(chunk, []).append(name)


def _fuse(
    legs: dict[str, list[uuid.UUID]],
) -> tuple[dict[uuid.UUID, float], dict[uuid.UUID, list[str]]]:
    """Weighted reciprocal rank fusion."""
    scores: dict[uuid.UUID, float] = {}
    reasons: dict[uuid.UUID, list[str]] = {}
    for name, ranking in legs.items():
        _add_leg(scores, reasons, name, ranking)
    return scores, reasons


def _rerank_score(evidence: Evidence, fused: float, terms: list[str], importance: float) -> float:
    """Combine the fused rank with direct evidence that the excerpt is about the query."""
    score = fused * RRF_K  # about 1.0 for a first place in one ranking
    if terms:
        content = set(identifier_tokens(evidence.content))
        location = set(identifier_tokens(f"{evidence.path} {evidence.symbol or ''}"))
        score += 0.8 * sum(t in content for t in terms) / len(terms)
        score += 0.6 * sum(t in location for t in terms) / len(terms)
    score += 0.2 * importance
    asks_for_tests = any(t.startswith("test") for t in terms)
    if not asks_for_tests and re.search(r"(^|/)(tests?|__tests__|spec)/|[._]test\.", evidence.path):
        score *= 0.7
    return round(score, 4)


def _drop_overlaps(ordered: list[Evidence]) -> list[Evidence]:
    """Remove excerpts mostly covered by a better one from the same file."""
    kept: list[Evidence] = []
    for item in ordered:
        size = item.end_line - item.start_line + 1
        covered = max(
            (
                min(item.end_line, other.end_line) - max(item.start_line, other.start_line) + 1
                for other in kept
                if other.path == item.path
            ),
            default=0,
        )
        if covered < size * 0.5:
            kept.append(item)
    return kept
