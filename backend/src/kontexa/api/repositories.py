"""Repositories, their code and their project memory."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from kontexa.api.deps import (
    Csrf,
    Gateway,
    RepositoryAdmin,
    RepositoryContext,
    RepositoryMember,
    RepositoryViewer,
    WorkspaceMember,
    WorkspaceViewer,
)
from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models import CodeSymbol, ProjectMemory, Repository, RepositoryFile
from kontexa.github.client import GitHubClient
from kontexa.github.connection import GitHubConnectionService
from kontexa.repositories.files import file_dependencies, file_symbols, get_file, symbol_relations
from kontexa.repositories.service import RepositoryService
from kontexa.retrieval.search import CodeRetriever
from kontexa.schemas.repositories import (
    AvailableRepository,
    CommitOut,
    FileEntry,
    FileOut,
    IssueOut,
    MemoryInput,
    MemoryOut,
    PullOut,
    Relation,
    RepositoryConnect,
    RepositoryOut,
    RepositoryUpdate,
    SearchHit,
    SearchOut,
    SymbolDetail,
    SymbolHit,
    SymbolOut,
)

router = APIRouter(prefix="/workspaces/{workspace_id}/repositories", tags=["Repositories"])


@router.get("", response_model=list[RepositoryOut])
async def list_repositories(ctx: WorkspaceViewer) -> list[Repository]:
    """Repositories connected to the workspace."""
    return await RepositoryService(ctx.db, ctx.settings).list(ctx.workspace_id)


@router.get("/available")
async def list_available(
    ctx: WorkspaceMember, page: Annotated[int, Query(ge=1, le=20)] = 1
) -> list[AvailableRepository]:
    """Repositories of the connected GitHub account, most recently pushed first."""
    github = await GitHubConnectionService(ctx.db, ctx.settings).require_client(ctx.workspace_id)
    connected = {
        r.full_name for r in await RepositoryService(ctx.db, ctx.settings).list(ctx.workspace_id)
    }
    return [
        AvailableRepository(**_pick(item), connected=item["full_name"] in connected)
        for item in await github.list_repositories(page)
    ]


def _pick(item: dict[str, Any]) -> dict[str, Any]:
    names = ("full_name", "description", "private", "language", "default_branch", "pushed_at")
    return {name: item.get(name) for name in names}


@router.post(
    "", response_model=RepositoryOut, status_code=status.HTTP_201_CREATED, dependencies=[Csrf]
)
async def connect_repository(payload: RepositoryConnect, ctx: WorkspaceMember) -> Repository:
    """Connect a GitHub repository and start indexing it."""
    return await RepositoryService(ctx.db, ctx.settings).connect(
        ctx.workspace_id, ctx.user.id, payload.full_name, payload.branch
    )


@router.get("/{repository_id}", response_model=RepositoryOut)
async def get_repository(ctx: RepositoryViewer) -> Repository:
    """One repository with its index state."""
    return ctx.repository


@router.patch("/{repository_id}", response_model=RepositoryOut, dependencies=[Csrf])
async def update_repository(payload: RepositoryUpdate, ctx: RepositoryAdmin) -> Repository:
    """Switch the indexed branch or change test commands and automatic reviews."""
    if payload.settings is not None:
        ctx.repository.settings = payload.settings.model_dump()
    if payload.branch and payload.branch != ctx.repository.branch:
        await RepositoryService(ctx.db, ctx.settings).switch_branch(ctx.repository, payload.branch)
    return ctx.repository


@router.delete("/{repository_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Csrf])
async def remove_repository(ctx: RepositoryAdmin) -> None:
    """Remove the repository and everything derived from it. GitHub is not changed."""
    await RepositoryService(ctx.db, ctx.settings).remove(ctx.repository, ctx.user.id)


@router.post("/{repository_id}/sync", response_model=RepositoryOut, dependencies=[Csrf])
async def sync_repository(ctx: RepositoryMember, force: bool = False) -> Repository:
    """Index the latest commit, reusing unchanged work; also resumes or retries a run.

    `force` rebuilds every file and vector from scratch.
    """
    await RepositoryService(ctx.db, ctx.settings).sync(ctx.repository, force=force)
    return ctx.repository


@router.post("/{repository_id}/cancel", response_model=RepositoryOut, dependencies=[Csrf])
async def cancel_indexing(ctx: RepositoryMember) -> Repository:
    """Stop indexing. The status becomes `cancelling` until the worker has stopped."""
    await RepositoryService(ctx.db, ctx.settings).cancel(ctx.repository, ctx.user.id)
    return ctx.repository


@router.get("/{repository_id}/files", response_model=list[FileEntry])
async def list_files(ctx: RepositoryViewer) -> list[FileEntry]:
    """All indexed files, for the file tree."""
    rows = await ctx.db.execute(
        select(
            RepositoryFile.path,
            RepositoryFile.language,
            RepositoryFile.line_count,
            RepositoryFile.size_bytes,
        )
        .where(RepositoryFile.repository_id == ctx.repository.id)
        .order_by(RepositoryFile.path)
    )
    return [FileEntry.model_validate(row) for row in rows]


@router.get("/{repository_id}/file")
async def read_file(ctx: RepositoryViewer, path: Annotated[str, Query(max_length=1000)]) -> FileOut:
    """A file with its symbols and dependencies."""
    file = await get_file(ctx.db, ctx.repository.id, path)
    imports, imported_by, packages = await file_dependencies(ctx.db, file.id)
    symbols = await file_symbols(ctx.db, file.id)
    return FileOut(
        **FileEntry.model_validate(file).model_dump(),
        content=file.content,
        symbols=[SymbolOut.model_validate(s) for s in symbols],
        imports=imports,
        imported_by=imported_by,
        packages=packages,
    )


@router.get("/{repository_id}/symbols")
async def find_symbols(
    ctx: RepositoryViewer,
    q: Annotated[str, Query(max_length=200)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[SymbolHit]:
    """Symbols by name. Without a query, the most important ones."""
    stmt = (
        select(CodeSymbol, RepositoryFile.path)
        .join(RepositoryFile, RepositoryFile.id == CodeSymbol.file_id)
        .where(CodeSymbol.repository_id == ctx.repository.id)
    )
    if q:
        name = func.lower(CodeSymbol.name)
        stmt = stmt.where(CodeSymbol.qualified_name.icontains(q, autoescape=True)).order_by(
            name != q.lower(), ~name.startswith(q.lower(), autoescape=True)
        )
    rows = await ctx.db.execute(stmt.order_by(CodeSymbol.importance.desc()).limit(limit))
    return [_hit(symbol, path) for symbol, path in rows]


def _hit(symbol: CodeSymbol, path: str) -> SymbolHit:
    return SymbolHit(**SymbolOut.model_validate(symbol).model_dump(), path=path)


@router.get("/{repository_id}/symbols/{symbol_id}")
async def get_symbol(ctx: RepositoryViewer, symbol_id: uuid.UUID) -> SymbolDetail:
    """A symbol with its callers and callees."""
    stmt = (
        select(CodeSymbol, RepositoryFile.path)
        .join(RepositoryFile, RepositoryFile.id == CodeSymbol.file_id)
        .where(CodeSymbol.id == symbol_id, CodeSymbol.repository_id == ctx.repository.id)
    )
    row = (await ctx.db.execute(stmt)).one_or_none()
    if row is None:
        raise ResourceNotFoundError("Symbol not found. The repository may have been re-indexed.")
    callers, callees = await symbol_relations(ctx.db, symbol_id)
    return SymbolDetail(
        **_hit(*row).model_dump(),
        callers=[Relation(**c) for c in callers],
        callees=[Relation(**c) for c in callees],
    )


@router.get("/{repository_id}/search")
async def search_code(
    ctx: RepositoryViewer,
    gateway: Gateway,
    q: Annotated[str, Query(min_length=2, max_length=500)],
    limit: Annotated[int, Query(ge=1, le=30)] = 12,
) -> SearchOut:
    """Hybrid search over the code."""
    result = await CodeRetriever(ctx.db, gateway).search(
        ctx.repository, q, limit=limit, user_id=ctx.user.id
    )
    return SearchOut(
        results=[SearchHit.model_validate(e) for e in result.evidence], degraded=result.degraded
    )


# --- Live data from GitHub ---


async def _github(ctx: RepositoryContext) -> GitHubClient:
    return await GitHubConnectionService(ctx.db, ctx.settings).client(ctx.workspace_id)


@router.get("/{repository_id}/branches")
async def list_branches(ctx: RepositoryViewer) -> list[str]:
    """Branch names."""
    return await (await _github(ctx)).list_branches(ctx.repository.full_name)


@router.get("/{repository_id}/commits")
async def list_commits(ctx: RepositoryViewer) -> list[CommitOut]:
    """Recent commits of the selected branch."""
    commits = await (await _github(ctx)).list_commits(
        ctx.repository.full_name, ctx.repository.branch
    )
    return [
        CommitOut(
            sha=item["sha"],
            message=item["commit"]["message"].split("\n", 1)[0],
            author=(item["commit"].get("author") or {}).get("name"),
            date=(item["commit"].get("author") or {}).get("date"),
        )
        for item in commits
    ]


@router.get("/{repository_id}/pulls")
async def list_pulls(ctx: RepositoryViewer) -> list[PullOut]:
    """Open pull requests."""
    return [
        PullOut(
            number=item["number"],
            title=item["title"],
            author=(item.get("user") or {}).get("login"),
            draft=bool(item.get("draft")),
            branch=item["head"]["ref"],
            url=item["html_url"],
            updated_at=item["updated_at"],
        )
        for item in await (await _github(ctx)).list_pulls(ctx.repository.full_name)
    ]


@router.get("/{repository_id}/issues")
async def list_issues(ctx: RepositoryViewer) -> list[IssueOut]:
    """Open issues."""
    return [
        IssueOut(
            number=item["number"],
            title=item["title"],
            body=item.get("body"),
            author=(item.get("user") or {}).get("login"),
            labels=[label["name"] for label in item.get("labels", [])],
            url=item["html_url"],
            updated_at=item["updated_at"],
        )
        for item in await (await _github(ctx)).list_issues(ctx.repository.full_name)
    ]


# --- Project memory ---


@router.get("/{repository_id}/memories", response_model=list[MemoryOut])
async def list_memories(ctx: RepositoryViewer) -> list[ProjectMemory]:
    """Rules and decisions that are added to every AI request."""
    stmt = (
        select(ProjectMemory)
        .where(ProjectMemory.repository_id == ctx.repository.id)
        .order_by(ProjectMemory.created_at)
    )
    return [*(await ctx.db.execute(stmt)).scalars()]


@router.post(
    "/{repository_id}/memories",
    response_model=MemoryOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Csrf],
)
async def add_memory(payload: MemoryInput, ctx: RepositoryMember) -> ProjectMemory:
    """Add a rule, decision or note."""
    memory = ProjectMemory(
        repository_id=ctx.repository.id, created_by=ctx.user.id, **payload.model_dump()
    )
    ctx.db.add(memory)
    await ctx.db.flush()
    return memory


@router.delete(
    "/{repository_id}/memories/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Csrf],
)
async def delete_memory(ctx: RepositoryMember, memory_id: uuid.UUID) -> None:
    """Delete a memory."""
    memory = await ctx.db.get(ProjectMemory, memory_id)
    if memory is None or memory.repository_id != ctx.repository.id:
        raise ResourceNotFoundError("Memory not found.")
    await ctx.db.delete(memory)
