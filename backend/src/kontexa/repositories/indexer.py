"""Index a repository: scan, parse, chunk, embed and link, reusing unchanged work.

A run compares git blob ids with the stored index, so unchanged files are neither read nor parsed.
Files, symbols, edges and chunks change in one transaction: a run that fails or is stopped before
that commit leaves the previous index untouched. Vectors are added afterwards in committed
batches, so an interrupted run continues where it stopped.
"""

import asyncio
import logging
import uuid
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import bindparam, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kontexa.ai.exceptions import AIProviderError, AIRateLimitError
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.codeintel.chunker import Chunk, build_search_text, chunk_file, embedding_text
from kontexa.codeintel.filters import is_path_indexable
from kontexa.codeintel.graph import FileNode, SymbolNode, build_edges, rank_symbols
from kontexa.codeintel.languages import GRAMMARS, detect_language
from kontexa.codeintel.parser import ParsedFile, parse_source
from kontexa.core.config import Settings
from kontexa.core.secrets import redact_credentials
from kontexa.database.models import CodeChunk, CodeEdge, CodeSymbol, Repository, RepositoryFile
from kontexa.github.connection import GitHubConnectionService
from kontexa.repositories.git import Git, checkout
from kontexa.repositories.progress import IndexCancelledError, ProgressTracker

logger = logging.getLogger(__name__)

INSERT_BATCH = 500
PARSE_BATCH = 100
# Upper bound of text per embedding request, well below every provider's token limit.
EMBED_BATCH_CHARS = 120_000
# A rate-limited provider is waited for a few times before the run ends with a warning.
RATE_LIMIT_WAITS = 6
MAX_RATE_LIMIT_WAIT_SECONDS = 60.0
_REGULAR_FILES = {"100644", "100755"}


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


@dataclass
class _Scan:
    """Indexable files at the commit (path to blob id) and those that need parsing."""

    blobs: dict[str, str] = field(default_factory=dict)
    changed: list[_SourceFile] = field(default_factory=list)
    skipped: int = 0


@dataclass
class _Pending:
    """Chunks to embed in one provider request."""

    ids: list[uuid.UUID]
    texts: list[str]


class RepositoryIndexer:
    """Brings the stored index of one repository up to date with its branch."""

    def __init__(
        self, sessions: async_sessionmaker[AsyncSession], settings: Settings, gateway: AIGateway
    ) -> None:
        self.sessions = sessions
        self.settings = settings
        self.gateway = gateway

    async def run(self, repository_id: uuid.UUID, *, force: bool = False, attempt: int = 1) -> None:
        """Index the head of the selected branch. Safe to repeat after a crash.

        Raises IndexCancelledError when the run was stopped; the repository is then `cancelled`.
        """
        async with self.sessions() as db:
            repo = await db.get(Repository, repository_id)
            if repo is None:
                return  # disconnected while the job was queued
            token = await GitHubConnectionService(db, self.settings).token(repo.workspace_id)
        tracker = ProgressTracker(self.sessions, repo, force=force, attempt=attempt)
        try:
            if not await tracker.start():
                raise IndexCancelledError
            await self._run(repo, tracker, token, force)
        except IndexCancelledError:
            await tracker.cancelled()
            raise

    async def _run(
        self, repo: Repository, tracker: ProgressTracker, token: str | None, force: bool
    ) -> None:
        await tracker.checkpoint("fetching")
        scan: _Scan | None = None
        async with checkout(self.settings, repo.full_name, branch=repo.branch, token=token) as git:
            commit = await git.head()
            if force or repo.indexed_commit != commit or repo.index_warning is not None:
                await tracker.checkpoint("scanning", commit=commit)
                stored = await self._stored_files(repo.id)
                scan = await self._scan(git, stored, force=force)
                await tracker.checkpoint(
                    files_total=len(scan.blobs),
                    files_changed=len(scan.changed),
                    files_removed=sum(path not in scan.blobs for path in stored),
                    files_skipped=scan.skipped,
                )
        if scan is not None:
            await self._update_index(repo.id, scan, stored, tracker, force=force)
        missing = await self._embed_missing(repo.id, repo.workspace_id, tracker)
        files = len(scan.blobs) if scan is not None else repo.file_count
        await tracker.finish(
            commit=commit,
            warning=self._warning(missing, scan.skipped if scan else 0),
            message=f"Indexed {files} files at {commit[:7]}",
        )

    async def _stored_files(self, repository_id: uuid.UUID) -> dict[str, tuple[uuid.UUID, str]]:
        async with self.sessions() as db:
            rows = await db.execute(
                select(RepositoryFile.id, RepositoryFile.path, RepositoryFile.content_hash).where(
                    RepositoryFile.repository_id == repository_id
                )
            )
            return {row.path: (row.id, row.content_hash) for row in rows}

    async def _scan(
        self, git: Git, stored: dict[str, tuple[uuid.UUID, str]], *, force: bool
    ) -> _Scan:
        # git already knows each file's blob id, so unchanged files are never read.
        listing = await git.run("ls-files", "--stage", "-z")
        return await asyncio.to_thread(self._select, git.root, listing, stored, force)

    def _select(
        self, root: Path, listing: str, stored: dict[str, tuple[uuid.UUID, str]], force: bool
    ) -> _Scan:
        scan = _Scan()
        for record in listing.split("\0"):
            if not record:
                continue
            meta, path = record.split("\t", 1)
            mode, blob, _ = meta.split(" ")
            if mode not in _REGULAR_FILES:
                continue  # links and submodules
            size = (root / path).stat().st_size
            if not is_path_indexable(path, size, self.settings.index_max_file_bytes).should_index:
                continue
            if len(scan.blobs) >= self.settings.index_max_files:
                scan.skipped += 1
                continue
            scan.blobs[path] = blob
            if not force and stored.get(path, (None, ""))[1] == blob:
                continue
            raw = (root / path).read_bytes()
            if b"\0" in raw[:8192]:
                del scan.blobs[path]  # binary content behind a text extension
                continue
            text = raw.decode("utf-8", "replace").replace("\r\n", "\n").replace("\0", "")
            scan.changed.append(
                _SourceFile(path, detect_language(path), redact_credentials(text), blob)
            )
        return scan

    async def _update_index(
        self,
        repository_id: uuid.UUID,
        scan: _Scan,
        stored: dict[str, tuple[uuid.UUID, str]],
        tracker: ProgressTracker,
        *,
        force: bool,
    ) -> None:
        rewritten = {source.path for source in scan.changed}
        stale = [
            file_id
            for path, (file_id, _) in stored.items()
            if path not in scan.blobs or path in rewritten
        ]
        async with self.sessions() as db:
            repo = await db.get_one(Repository, repository_id)
            model = self.gateway.embedding_model
            # Vectors of another model are not comparable, so they are all recomputed.
            reusable = {} if repo.embedding_model != model else await self._embeddings(db, stale)

            await tracker.checkpoint("parsing", files_parsed=0)
            analysed: list[_Analysed] = []
            for start in range(0, len(scan.changed), PARSE_BATCH):
                batch = scan.changed[start : start + PARSE_BATCH]
                analysed += await asyncio.to_thread(self._analyse, batch)
                await tracker.checkpoint(files_parsed=len(analysed))

            await tracker.checkpoint("storing")
            for start in range(0, len(stale), INSERT_BATCH):
                batch_ids = stale[start : start + INSERT_BATCH]
                await db.execute(delete(RepositoryFile).where(RepositoryFile.id.in_(batch_ids)))
            reused = await self._store(db, repo, analysed, reusable)
            if stale or analysed:
                await tracker.checkpoint("building_graph", embeddings_reused=reused)
                await self._rebuild_graph(db, repo)
            # The repository row is written last: progress checkpoints update it meanwhile.
            if repo.embedding_model != model:
                await db.execute(
                    update(CodeChunk)
                    .where(CodeChunk.repository_id == repo.id)
                    .values(embedding=None)
                )
                repo.embedding_model = model
            await self._refresh_statistics(db, repo, len(scan.blobs))
            await db.commit()

    def _warning(self, missing: int, skipped: int) -> str | None:
        warnings = []
        if missing:
            warnings.append(
                f"{missing} code sections have no embedding yet because the AI provider was "
                "unavailable or rate limited. Search still works by keyword; sync again to "
                "complete it."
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
        self, db: AsyncSession, file_ids: list[uuid.UUID]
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
    ) -> int:
        """Insert the parsed files. Returns how many chunks kept an existing vector."""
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
        reused = sum(row["embedding"] is not None for row in chunks)
        for model, rows in ((RepositoryFile, files), (CodeSymbol, symbols), (CodeChunk, chunks)):
            for start in range(0, len(rows), INSERT_BATCH):
                await db.execute(model.__table__.insert(), rows[start : start + INSERT_BATCH])  # type: ignore[attr-defined]
        return reused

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

    async def _embed_missing(
        self, repository_id: uuid.UUID, workspace_id: uuid.UUID, tracker: ProgressTracker
    ) -> int:
        """Embed chunks without a vector. Returns how many are left when the provider fails.

        Requests run concurrently up to `index_embed_concurrency`; results are committed batch by
        batch, so a restarted or resumed run only embeds what is still missing. A rate-limited
        provider is waited for (honouring its retry delay) with one request at a time.
        """
        async with self.sessions() as db:
            total, done = (
                await db.execute(
                    select(func.count(), func.count(CodeChunk.embedding)).where(
                        CodeChunk.repository_id == repository_id
                    )
                )
            ).one()
            await tracker.checkpoint("embedding", chunks_total=total, chunks_embedded=done)
            usage = UsageContext(db, workspace_id, None, "index")
            concurrency = self.settings.index_embed_concurrency
            size = self.gateway.embedding_batch_size
            waits = 0
            last: uuid.UUID | None = None
            while page := await self._unembedded(db, repository_id, last, size * concurrency):
                last = page[-1][0]
                queue = deque(_batches(page, size))
                while queue:
                    window = [queue.popleft() for _ in range(min(concurrency, len(queue)))]
                    results = await asyncio.gather(
                        *(self.gateway.generate_embeddings(b.texts, usage) for b in window),
                        return_exceptions=True,
                    )
                    failed: list[tuple[_Pending, AIProviderError]] = []
                    written = 0
                    for batch, result in zip(window, results, strict=True):
                        if isinstance(result, AIProviderError):
                            failed.append((batch, result))
                        elif isinstance(result, BaseException):
                            raise result
                        else:
                            await self._write_vectors(db, batch, result.embeddings)
                            written += len(batch.ids)
                    await db.commit()
                    done += written
                    limited = [e for _, e in failed if isinstance(e, AIRateLimitError)]
                    if failed and (len(limited) < len(failed) or waits >= RATE_LIMIT_WAITS):
                        logger.warning(
                            "Embedding stopped for %s: %s",
                            repository_id,
                            failed[0][1].internal_message,
                        )
                        await tracker.checkpoint(chunks_embedded=done, invalidate_search=True)
                        return total - done
                    if not failed:
                        waits = 0
                        await tracker.checkpoint(
                            chunks_embedded=done, waiting_until=None, invalidate_search=True
                        )
                        continue
                    waits += 1
                    concurrency = 1
                    delay = _rate_limit_delay(limited, waits)
                    resume_at = datetime.now(UTC) + timedelta(seconds=delay)
                    await tracker.checkpoint(
                        chunks_embedded=done,
                        waiting_until=resume_at.isoformat(),
                        invalidate_search=written > 0,
                    )
                    await asyncio.sleep(delay)
                    queue.extendleft(reversed([batch for batch, _ in failed]))
        return 0

    async def _unembedded(
        self, db: AsyncSession, repository_id: uuid.UUID, after: uuid.UUID | None, limit: int
    ) -> list[tuple[uuid.UUID, str]]:
        """The next chunks without a vector, as (id, text to embed), in id order."""
        stmt = (
            select(CodeChunk.id, CodeChunk.content, RepositoryFile.path, CodeSymbol.qualified_name)
            .join(RepositoryFile, RepositoryFile.id == CodeChunk.file_id)
            .outerjoin(CodeSymbol, CodeSymbol.id == CodeChunk.symbol_id)
            .where(CodeChunk.repository_id == repository_id, CodeChunk.embedding.is_(None))
            .order_by(CodeChunk.id)
            .limit(limit)
        )
        if after is not None:
            stmt = stmt.where(CodeChunk.id > after)
        rows = await db.execute(stmt)
        return [
            (row.id, embedding_text(row.path, row.qualified_name or "", row.content))
            for row in rows
        ]

    async def _write_vectors(
        self, db: AsyncSession, batch: _Pending, vectors: list[list[float]]
    ) -> None:
        table = CodeChunk.__table__
        statement = (
            table.update()  # type: ignore[attr-defined]
            .where(table.c.id == bindparam("key"))
            .values(embedding=bindparam("vector"))
        )
        await db.execute(
            statement,
            [{"key": key, "vector": v} for key, v in zip(batch.ids, vectors, strict=True)],
        )

    async def _refresh_statistics(
        self, db: AsyncSession, repo: Repository, file_count: int
    ) -> None:
        lines = await db.execute(
            select(RepositoryFile.language, func.sum(RepositoryFile.line_count))
            .where(
                RepositoryFile.repository_id == repo.id,
                RepositoryFile.language.in_(list(GRAMMARS)),
            )
            .group_by(RepositoryFile.language)
            .order_by(func.sum(RepositoryFile.line_count).desc())
            .limit(1)
        )
        top = lines.first()
        repo.language = top[0] if top else None
        repo.file_count = file_count
        for column, model in (("symbol_count", CodeSymbol), ("chunk_count", CodeChunk)):
            stmt = select(func.count()).where(model.repository_id == repo.id)
            setattr(repo, column, (await db.execute(stmt)).scalar_one())
        repo.index_version += 1


def _batches(rows: list[tuple[uuid.UUID, str]], size: int) -> list[_Pending]:
    """Group chunks into requests limited by count and by characters."""
    batches: list[_Pending] = []
    current = _Pending([], [])
    chars = 0
    for key, text in rows:
        if current.ids and (len(current.ids) >= size or chars + len(text) > EMBED_BATCH_CHARS):
            batches.append(current)
            current, chars = _Pending([], []), 0
        current.ids.append(key)
        current.texts.append(text)
        chars += len(text)
    if current.ids:
        batches.append(current)
    return batches


def _rate_limit_delay(errors: list[AIRateLimitError], waits: int) -> float:
    """The provider's own retry delay if it gave one, otherwise exponential backoff."""
    hinted = [e.retry_after_seconds for e in errors if e.retry_after_seconds]
    delay = max(hinted) if hinted else 5.0 * 2 ** (waits - 1)
    return min(MAX_RATE_LIMIT_WAIT_SECONDS, delay)
