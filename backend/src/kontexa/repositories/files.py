"""Read files and symbols from the stored index."""

import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, undefer

from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models import CodeEdge, CodeSymbol, RepositoryFile


async def get_file(db: AsyncSession, repository_id: uuid.UUID, path: str) -> RepositoryFile:
    """Load a file with its content."""
    stmt = (
        select(RepositoryFile)
        .options(undefer(RepositoryFile.content))
        .where(RepositoryFile.repository_id == repository_id, RepositoryFile.path == path)
    )
    file = (await db.execute(stmt)).scalar_one_or_none()
    if file is None:
        raise ResourceNotFoundError(f"{path} is not in the index.")
    return file


async def file_symbols(db: AsyncSession, file_id: uuid.UUID) -> list[CodeSymbol]:
    """Symbols of a file in source order."""
    stmt = select(CodeSymbol).where(CodeSymbol.file_id == file_id).order_by(CodeSymbol.position)
    return list((await db.execute(stmt)).scalars())


async def file_dependencies(
    db: AsyncSession, file_id: uuid.UUID
) -> tuple[list[str], list[str], list[str]]:
    """Files it imports, files that import it, and external packages it imports."""
    target = aliased(RepositoryFile)
    outgoing = (
        await db.execute(
            select(CodeEdge.target_name, target.path)
            .outerjoin(target, target.id == CodeEdge.target_file_id)
            .where(CodeEdge.source_file_id == file_id, CodeEdge.kind == "imports")
        )
    ).all()
    incoming = await db.execute(
        select(RepositoryFile.path)
        .join(CodeEdge, CodeEdge.source_file_id == RepositoryFile.id)
        .where(CodeEdge.target_file_id == file_id, CodeEdge.kind == "imports")
    )
    return (
        sorted({path for _, path in outgoing if path}),
        sorted(set(incoming.scalars())),
        sorted({name for name, path in outgoing if not path}),
    )


async def symbol_relations(
    db: AsyncSession, symbol_id: uuid.UUID, *, limit: int = 50
) -> tuple[list[dict], list[dict]]:
    """Callers (or subclasses) and callees (or base types) of a symbol."""
    source, target = aliased(CodeSymbol), aliased(CodeSymbol)
    source_file, target_file = aliased(RepositoryFile), aliased(RepositoryFile)
    stmt = (
        select(CodeEdge, source, source_file.path, target, target_file.path)
        .join(source_file, source_file.id == CodeEdge.source_file_id)
        .join(target, target.id == CodeEdge.target_symbol_id)
        .join(target_file, target_file.id == target.file_id)
        .outerjoin(source, source.id == CodeEdge.source_symbol_id)
        .where(or_(CodeEdge.source_symbol_id == symbol_id, CodeEdge.target_symbol_id == symbol_id))
        .order_by(CodeEdge.confidence.desc())
        .limit(limit * 2)
    )
    callers: list[dict] = []
    callees: list[dict] = []
    for edge, src, src_path, dst, dst_path in await db.execute(stmt):
        common = {"kind": edge.kind, "confidence": edge.confidence}
        if edge.target_symbol_id == symbol_id:
            callers.append(
                common
                | {
                    "symbol_id": str(src.id) if src else None,
                    "name": src.qualified_name if src else "(module level)",
                    "path": src_path,
                    "line": edge.line,
                }
            )
        else:
            callees.append(
                common
                | {
                    "symbol_id": str(dst.id),
                    "name": dst.qualified_name,
                    "path": dst_path,
                    "line": dst.start_line,
                }
            )
    return callers[:limit], callees[:limit]
