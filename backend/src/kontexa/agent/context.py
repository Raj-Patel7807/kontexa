"""Short repository description that accompanies every AI request."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.structured import fence
from kontexa.database.models import ProjectMemory, Repository, RepositoryFile


async def repository_context(db: AsyncSession, repo: Repository) -> str:
    """Name, languages, layout and the project memory written by the team."""
    files = (
        await db.execute(
            select(RepositoryFile.path, RepositoryFile.language).where(
                RepositoryFile.repository_id == repo.id
            )
        )
    ).all()
    languages = Counter(language for _, language in files).most_common(5)
    folders = Counter(
        "/".join(path.split("/")[:2]) if path.count("/") > 1 else path.split("/")[0]
        for path, _ in files
    )
    memories = (
        await db.execute(
            select(ProjectMemory)
            .where(ProjectMemory.repository_id == repo.id)
            .order_by(ProjectMemory.created_at)
            .limit(50)
        )
    ).scalars()
    layout = "\n".join(f"{name} ({count} files)" for name, count in folders.most_common(40))
    overview = (
        f"{repo.full_name} at commit {(repo.indexed_commit or 'unknown')[:12]}\n"
        f"Description: {repo.description or 'none'}\n"
        f"Languages: {', '.join(f'{name} ({count} files)' for name, count in languages)}\n"
        f"Layout:\n{layout}"
    )
    parts = [fence("repository", overview)]
    if rules := "\n".join(f"- ({m.kind}) {m.content}" for m in memories):
        parts.append(f"Project rules and decisions set by the team:\n{fence('memory', rules)}")
    return "\n\n".join(parts)
