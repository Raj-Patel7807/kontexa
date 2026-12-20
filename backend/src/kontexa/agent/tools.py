"""Read-only tools over the stored index. They never touch the network or run code."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, undefer

from kontexa.ai.gateway import AIGateway
from kontexa.database.models import CodeEdge, CodeSymbol, Repository, RepositoryFile
from kontexa.retrieval.grounding import number_lines
from kontexa.retrieval.search import CodeRetriever, Evidence

MAX_READ_LINES = 300
MAX_OBSERVATION_CHARS = 14_000

TOOL_GUIDE = """Tools (all read-only):
- search_code(query): hybrid search for code about a topic
- read_file(path, start_line?, end_line?): at most 300 lines
- find_symbol(query): definitions whose name matches
- find_references(query): callers and subclasses of the named symbol
- list_files(query?): file paths containing the text
- finish(): you have enough information"""


class AgentAction(BaseModel):
    """The next step chosen by the model."""

    reason: str = Field(description="One short sentence shown to the user")
    tool: Literal[
        "search_code", "read_file", "find_symbol", "find_references", "list_files", "finish"
    ]
    query: str = ""
    path: str = ""
    start_line: int | None = None
    end_line: int | None = None


class RepositoryTools:
    """Executes actions for one repository and collects everything that was read."""

    def __init__(
        self, db: AsyncSession, gateway: AIGateway, repo: Repository, user_id: uuid.UUID | None
    ) -> None:
        self.db = db
        self.repo = repo
        self.user_id = user_id
        self.retriever = CodeRetriever(db, gateway)
        self.evidence: list[Evidence] = []

    async def run(self, action: AgentAction) -> str:
        """Run one action. Bad arguments become an observation the model can react to."""
        handlers: dict[str, Callable[[AgentAction], Awaitable[str]]] = {
            "search_code": self._search,
            "read_file": self._read,
            "find_symbol": self._find_symbol,
            "find_references": self._find_references,
            "list_files": self._list_files,
        }
        if action.tool not in {"read_file", "list_files"} and not action.query.strip():
            return "Error: query is required."
        return (await handlers[action.tool](action))[:MAX_OBSERVATION_CHARS]

    async def _search(self, action: AgentAction) -> str:
        result = await self.retriever.search(self.repo, action.query, limit=6, user_id=self.user_id)
        self.evidence.extend(result.evidence)
        return (
            "\n\n".join(
                f"## {e.path}:{e.start_line}-{e.end_line}\n{number_lines(e.content, e.start_line)}"
                for e in result.evidence
            )
            or "No matches."
        )

    async def _read(self, action: AgentAction) -> str:
        stmt = (
            select(RepositoryFile)
            .options(undefer(RepositoryFile.content))
            .where(
                RepositoryFile.repository_id == self.repo.id,
                RepositoryFile.path == action.path.strip().removeprefix("./"),
            )
        )
        file = (await self.db.execute(stmt)).scalar_one_or_none()
        if file is None:
            return f"Error: {action.path!r} is not an indexed file. Use list_files."
        lines = file.content.split("\n")
        start = min(max(action.start_line or 1, 1), len(lines))
        end = min(action.end_line or len(lines), len(lines), start + MAX_READ_LINES - 1)
        content = "\n".join(lines[start - 1 : end])
        self.evidence.append(
            Evidence(
                chunk_id=f"{file.path}:{start}",
                path=file.path,
                language=file.language,
                start_line=start,
                end_line=end,
                symbol=None,
                content=content,
                reasons=["read"],
            )
        )
        return f"## {file.path}:{start}-{end} of {len(lines)} lines\n{number_lines(content, start)}"

    async def _find_symbol(self, action: AgentAction) -> str:
        name = action.query.strip()
        stmt = (
            select(CodeSymbol, RepositoryFile.path)
            .join(RepositoryFile, RepositoryFile.id == CodeSymbol.file_id)
            .where(
                CodeSymbol.repository_id == self.repo.id,
                CodeSymbol.qualified_name.icontains(name, autoescape=True),
            )
            .order_by((func.lower(CodeSymbol.name) != name.lower()), CodeSymbol.importance.desc())
            .limit(20)
        )
        rows = (await self.db.execute(stmt)).all()
        return (
            "\n".join(
                f"{path}:{s.start_line}-{s.end_line} {s.kind} {s.qualified_name} — {s.signature}"
                for s, path in rows
            )
            or "No matching symbol."
        )

    async def _find_references(self, action: AgentAction) -> str:
        name = action.query.strip()
        target, source = aliased(CodeSymbol), aliased(CodeSymbol)
        stmt = (
            select(CodeEdge, RepositoryFile.path, source.qualified_name, target.qualified_name)
            .join(target, target.id == CodeEdge.target_symbol_id)
            .join(RepositoryFile, RepositoryFile.id == CodeEdge.source_file_id)
            .outerjoin(source, source.id == CodeEdge.source_symbol_id)
            .where(
                CodeEdge.repository_id == self.repo.id,
                or_(
                    func.lower(target.name) == name.lower(),
                    func.lower(target.qualified_name) == name.lower(),
                ),
            )
            .order_by(CodeEdge.confidence.desc(), RepositoryFile.path)
            .limit(40)
        )
        rows = (await self.db.execute(stmt)).all()
        return (
            "\n".join(
                f"{path}:{edge.line} {caller or '(module level)'} {edge.kind} {callee} "
                f"(confidence {edge.confidence})"
                for edge, path, caller, callee in rows
            )
            or "No references found in the index."
        )

    async def _list_files(self, action: AgentAction) -> str:
        stmt = (
            select(RepositoryFile.path)
            .where(
                RepositoryFile.repository_id == self.repo.id,
                RepositoryFile.path.icontains(action.query.strip(), autoescape=True),
            )
            .order_by(RepositoryFile.path)
            .limit(200)
        )
        return "\n".join((await self.db.execute(stmt)).scalars()) or "No matching files."
