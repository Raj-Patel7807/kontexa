"""Index a repository: scan, parse, chunk, embed and link, reusing unchanged work."""

import asyncio
import hashlib
import logging
import uuid
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import bindparam, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kontexa.ai.exceptions import AIProviderError
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.codeintel.chunker import Chunk, build_search_text, chunk_file, embedding_text
from kontexa.codeintel.filters import is_path_indexable
from kontexa.codeintel.graph import FileNode, SymbolNode, build_edges, rank_symbols
from kontexa.codeintel.languages import GRAMMARS, detect_language
from kontexa.codeintel.parser import ParsedFile, parse_source
from kontexa.core.config import Settings
from kontexa.core.events import record_event
from kontexa.core.secrets import redact_credentials
from kontexa.database.models import CodeChunk, CodeEdge, CodeSymbol, Repository, RepositoryFile
from kontexa.github.connection import GitHubConnectionService
from kontexa.repositories.git import checkout

logger = logging.getLogger(__name__)

EMBED_BATCH = 64
INSERT_BATCH = 500


@dataclass
class _SourceFile:
    path: str
    language: str
    content: str
    content_hash: str


@dataclass
class _Analysed:
    source: _SourceFile
    parsed: ParsedFile
    chunks: list[Chunk]


class RepositoryIndexer:
    """Brings the stored index of one repository up to date with its branch."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], settings: Settings, gateway: AIGateway
    ) -> None:
        self.sessions = sessions
        self.settings = settings
        self.gateway = gateway

    async def run(self, repository_id: uuid.UUID, *, force: bool = False) -> None:
        """Index the head of the selected branch. Safe to repeat after a crash."""
        async with self.sessions() as db:
            repo = await db.get(Repository, repository_id)
            if repo is None:
                return  # disconnected while the job was queued
            token = await GitHubConnectionService(db, self.settings).token(repo.workspace_id)
            repo.index_status, repo.index_error = "indexing", None
            self._progress(db, repo, "Fetching the repository")
            await db.commit()

        async with checkout(self.settings, repo.full_name, branch=repo.branch, token=token) as git:
            commit = await git.head()
            unchanged = repo.indexed_commit == commit and repo.index_warning is None
            sources: list[_SourceFile] = []
            skipped = 0
            if force or not unchanged:
                sources, skipped = await asyncio.to_thread(self._scan, git.root)

        async with self.sessions() as db:
            repo = await db.get(Repository, repository_id)
            if repo is None:
                return
            if force or not unchanged:
                await self._update_index(db, repo, sources, force=force)
                # From here on the new code is browsable and searchable by keyword.
                await db.commit()
                missing = await self._embed_missing(db, repo)
                repo.index_warning = self._warning(missing, skipped)
            repo.index_status = "ready"
            repo.indexed_commit = commit
            repo.indexed_at = datetime.now(UTC)
            record_event(
                db,
                workspace_id=repo.workspace_id,
                repository_id=repo.id,
                type="repository.indexed",
                message=f"Indexed {repo.file_count} files at {commit[:7]}",
            )
            await db.commit()

    def _progress(self, db: AsyncSession, repo: Repository, message: str) -> None:
        record_event(
            db,
            workspace_id=repo.workspace_id,
            repository_id=repo.id,
            type="repository.indexing",
            message=message,
        )

    def _scan(self, root: Path) -> tuple[list[_SourceFile], int]:
        """Read every indexable text file. Returns the files and how many were over the limit."""
        sources: list[_SourceFile] = []
        skipped = 0
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root).as_posix()
            if relative.startswith(".git/") or not path.is_file() or path.is_symlink():
                continue
            size = path.stat().st_size
            if not is_path_indexable(
                relative, size, self.settings.index_max_file_bytes
            ).should_index:
                continue
            raw = path.read_bytes()
            if b"\0" in raw[:8192]:
                continue
            if len(sources) >= self.settings.index_max_files:
                skipped += 1
                continue
            text = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\0", "")
            sources.append(
                _SourceFile(
                    path=relative,
                    language=detect_language(relative),
                    content=redact_credentials(text),
                    content_hash=hashlib.sha256(raw).hexdigest(),
                )
            )
        return sources, skipped

    async def _update_index(
        self,
        db: AsyncSession,
        repo: Repository,
        sources: list[_SourceFile],
        *,
        force: bool,
    ) -> None:
        stored = {
            row.path: (row.id, row.content_hash)
            for row in await db.execute(
                select(RepositoryFile.id, RepositoryFile.path, RepositoryFile.content_hash).where(
                    RepositoryFile.repository_id == repo.id
                )
            )
        }
        hashes = {source.path: source.content_hash for source in sources}
        changed = [
            s for s in sources if force or stored.get(s.path, (None, ""))[1] != s.content_hash
        ]
        rewritten = {s.path for s in changed}
        stale = [
            file_id
            for path, (file_id, _) in stored.items()
            if path not in hashes or path in rewritten
        ]

        model = self.gateway.embedding_model
        # Vectors of another model are not comparable, so they are all recomputed.
        reusable = {} if repo.embedding_model != model else await self._embeddings(db, repo, stale)
        analysed = await asyncio.to_thread(self._analyse, changed)
        for start in range(0, len(stale), INSERT_BATCH):
            batch = stale[start : start + INSERT_BATCH]
            await db.execute(delete(RepositoryFile).where(RepositoryFile.id.in_(batch)))
        await self._store(db, repo, analysed, reusable)
        if stale or analysed:
            await self._rebuild_graph(db, repo)
        if repo.embedding_model != model:
            await db.execute(
                update(CodeChunk).where(CodeChunk.repository_id == repo.id).values(embedding=None)
            )
            repo.embedding_model = model
        await self._refresh_statistics(db, repo, sources)

    def _warning(self, missing: int, skipped: int) -> str | None:
        warnings = []
        if missing:
            warnings.append(
                f"{missing} code sections have no embedding because the AI provider was "
                "unavailable. Search still works by keyword; sync again to complete it."
            )
        if skipped:
            warnings.append(
                f"{skipped} files were skipped (limit {self.settings.index_max_files})."
            )
        return " ".join(warnings) or None

    def _analyse(self, sources: list[_SourceFile]) -> list[_Analysed]:
        analysed = []
        for source in sources:
            parsed = parse_source(source.language, source.content)
            analysed.append(_Analysed(source, parsed, chunk_file(source.content, parsed.symbols)))
        return analysed

    async def _embeddings(
        self, db: AsyncSession, repo: Repository, file_ids: list[uuid.UUID]
    ) -> dict[str, list[float]]:
        """Vectors of chunks that are about to be replaced, keyed by content."""
        reusable: dict[str, list[float]] = {}
        for start in range(0, len(file_ids), INSERT_BATCH):
            rows = await db.execute(
                select(RepositoryFile.path, CodeChunk.content_hash, CodeChunk.embedding)
                .join(RepositoryFile, RepositoryFile.id == CodeChunk.file_id)
                .where(
                    CodeChunk.file_id.in_(file_ids[start : start + INSERT_BATCH]),
                    CodeChunk.embedding.is_not(None),
                )
            )
            # The path is part of the embedded text, so it is part of the key.
            reusable.update({f"{path}:{digest}": vector for path, digest, vector in rows})
        return reusable

    async def _store(
        self,
        db: AsyncSession,
        repo: Repository,
        analysed: list[_Analysed],
        reusable: dict[str, list[float]],
    ) -> None:
        files: list[dict] = []
        symbols: list[dict] = []
        chunks: list[dict] = []
        for item in analysed:
            source, parsed, file_id = item.source, item.parsed, uuid.uuid4()
            files.append(
                {
                    "id": file_id,
                    "repository_id": repo.id,
                    "path": source.path,
                    "language": source.language,
                    "content_hash": source.content_hash,
                    "size_bytes": len(source.content.encode("utf-8")),
                    "line_count": source.content.count("\n") + 1,
                    "content": source.content,
                    "references": {
                        key: [(r.name, r.line, r.source) for r in getattr(parsed, key)]
                        for key in ("calls", "imports", "bases")
                    },
                }
            )
            symbol_ids = [uuid.uuid4() for _ in parsed.symbols]
            for position, symbol in enumerate(parsed.symbols):
                fields = asdict(symbol)
                parent = fields.pop("parent")
                symbols.append(
                    {
                        **fields,
                        "id": symbol_ids[position],
                        "position": position,
                        "repository_id": repo.id,
                        "file_id": file_id,
                        "parent_id": symbol_ids[parent] if parent is not None else None,
                        "importance": 0.0,
                    }
                )
            for chunk in item.chunks:
                owner = (
                    parsed.symbols[chunk.symbol].qualified_name if chunk.symbol is not None else ""
                )
                chunks.append(
                    {
                        "id": uuid.uuid4(),
                        "repository_id": repo.id,
                        "file_id": file_id,
                        "symbol_id": symbol_ids[chunk.symbol] if chunk.symbol is not None else None,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                        "content": chunk.content,
                        "content_hash": chunk.content_hash,
                        "search_text": build_search_text(source.path, owner, chunk.content),
                        "embedding": reusable.get(f"{source.path}:{chunk.content_hash}"),
                    }
                )
        for model, rows in ((RepositoryFile, files), (CodeSymbol, symbols), (CodeChunk, chunks)):
            for start in range(0, len(rows), INSERT_BATCH):
                await db.execute(model.__table__.insert(), rows[start : start + INSERT_BATCH])  # type: ignore[attr-defined]

    async def _rebuild_graph(self, db: AsyncSession, repo: Repository) -> None:
        """Recompute all edges: one changed file can alter how names resolve elsewhere."""
        symbols: dict[uuid.UUID, list[SymbolNode]] = {}
        rows = await db.execute(
            select(CodeSymbol.id, CodeSymbol.file_id, CodeSymbol.name, CodeSymbol.kind)
            .where(CodeSymbol.repository_id == repo.id)
            .order_by(CodeSymbol.file_id, CodeSymbol.position)
        )
        for row in rows:
            symbols.setdefault(row.file_id, []).append(SymbolNode(*row))
        files = [
            FileNode(row.id, row.path, row.language, row.references, symbols.get(row.id, []))
            for row in await db.execute(
                select(
                    RepositoryFile.id,
                    RepositoryFile.path,
                    RepositoryFile.language,
                    RepositoryFile.references,
                ).where(RepositoryFile.repository_id == repo.id)
            )
        ]
        edges = await asyncio.to_thread(build_edges, files)
        symbol_ids = [s.id for group in symbols.values() for s in group]
        ranks = await asyncio.to_thread(rank_symbols, symbol_ids, edges)

        await db.execute(delete(CodeEdge).where(CodeEdge.repository_id == repo.id))
        edge_rows = [{**asdict(e), "id": uuid.uuid4(), "repository_id": repo.id} for e in edges]
        for start in range(0, len(edge_rows), INSERT_BATCH):
            await db.execute(
                CodeEdge.__table__.insert(),  # type: ignore[attr-defined]
                edge_rows[start : start + INSERT_BATCH],
            )
        table = CodeSymbol.__table__
        rank_rows = [{"key": key, "rank": rank} for key, rank in ranks.items()]
        statement = (
            table.update()  # type: ignore[attr-defined]
            .where(table.c.id == bindparam("key"))
            .values(importance=bindparam("rank"))
        )
        for start in range(0, len(rank_rows), INSERT_BATCH):
            await db.execute(statement, rank_rows[start : start + INSERT_BATCH])

    async def _embed_missing(self, db: AsyncSession, repo: Repository) -> int:
        """Embed chunks without a vector, committing each batch so a restart continues there.

        Returns how many chunks are left if the provider fails.
        """
        rows = (
            await db.execute(
                select(
                    CodeChunk.id,
                    CodeChunk.content,
                    RepositoryFile.path,
                    CodeSymbol.qualified_name,
                )
                .join(RepositoryFile, RepositoryFile.id == CodeChunk.file_id)
                .outerjoin(CodeSymbol, CodeSymbol.id == CodeChunk.symbol_id)
                .where(CodeChunk.repository_id == repo.id, CodeChunk.embedding.is_(None))
            )
        ).all()
        usage = UsageContext(db, repo.workspace_id, None, "index")
        table = CodeChunk.__table__
        statement = (
            table.update()  # type: ignore[attr-defined]
            .where(table.c.id == bindparam("key"))
            .values(embedding=bindparam("vector"))
        )
        for start in range(0, len(rows), EMBED_BATCH):
            batch = rows[start : start + EMBED_BATCH]
            texts = [embedding_text(r.path, r.qualified_name or "", r.content) for r in batch]
            try:
                response = await self.gateway.generate_embeddings(texts, usage)
            except AIProviderError as exc:
                logger.warning("Embedding stopped for %s: %s", repo.id, exc.internal_message)
                return len(rows) - start
            await db.execute(
                statement,
                [
                    {"key": row.id, "vector": vector}
                    for row, vector in zip(batch, response.embeddings, strict=True)
                ],
            )
            repo.index_version += 1  # cached searches did not see these vectors
            done = start + len(batch)
            self._progress(db, repo, f"Embedded {done} of {len(rows)} code sections")
            await db.commit()
        return 0

    async def _refresh_statistics(
        self, db: AsyncSession, repo: Repository, sources: list[_SourceFile]
    ) -> None:
        lines: Counter[str] = Counter()
        for source in sources:
            if source.language in GRAMMARS:
                lines[source.language] += source.content.count("\n") + 1
        repo.language = lines.most_common(1)[0][0] if lines else None
        repo.file_count = len(sources)
        for column, model in (("symbol_count", CodeSymbol), ("chunk_count", CodeChunk)):
            stmt = select(func.count()).where(model.repository_id == repo.id)
            setattr(repo, column, (await db.execute(stmt)).scalar_one())
        repo.index_version += 1
