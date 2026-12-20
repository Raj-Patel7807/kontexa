"""Explore the code and propose a plan that a person can approve."""

import re
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.agent.context import repository_context
from kontexa.agent.explorer import Explorer
from kontexa.agent.tools import RepositoryTools
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.ai.structured import fence, generate_structured
from kontexa.core.exceptions import ValidationError
from kontexa.database.models import Repository, RepositoryFile, Task, TaskPlan
from kontexa.tasks.schemas import Plan

MAX_PLAN_FILES = 20
_PROTECTED = re.compile(
    r"(^|/)(\.git|\.github/workflows|\.circleci)(/|$)|(^|/)\.env(\.(?!example$)[^/]*)?$"
    r"|(^|/)(id_rsa|id_ed25519)$|\.(pem|key|p12|pfx)$|(^|/)\.gitlab-ci\.ya?ml$",
    re.IGNORECASE,
)

_SYSTEM = """You plan a code change for a developer to approve before anything is modified. Base
the plan on the code you were shown. List every file that has to change, including tests. Keep the
change as small as the task allows, follow the existing structure, and do not plan unrelated
refactoring. State assumptions openly. Acceptance criteria must be checkable from the patch."""


def path_problem(path: str) -> str | None:
    """Why the agent may not touch a path, or None."""
    parts = path.split("/")
    if not path or path.startswith("/") or "\\" in path or ":" in path or ".." in parts:
        return "is not a valid repository path"
    if "" in parts or "." in parts or "\0" in path:
        return "is not a valid repository path"
    if _PROTECTED.search(path):
        return "is protected (secrets, git data or CI configuration)"
    return None


async def create_plan(
    db: AsyncSession,
    gateway: AIGateway,
    task: Task,
    repo: Repository,
    previous: TaskPlan | None,
    on_step: Callable[[str], Awaitable[None]],
) -> Plan:
    """Investigate the repository and return a validated plan."""
    usage = UsageContext(db, task.workspace_id, task.created_by, "task")
    context = await repository_context(db, repo)
    goal = f"Plan this task:\n{fence('task', f'{task.title}\n\n{task.description}')}"
    if previous is not None and previous.feedback:
        goal += (
            f"\n\nThe previous plan was rejected. Feedback:\n{fence('feedback', previous.feedback)}"
            f"\n\nPrevious plan:\n{fence('plan', Plan(**previous.content).model_dump_json())}"
        )
    tools = RepositoryTools(db, gateway, repo, task.created_by)
    explorer = Explorer(gateway, tools, usage, max_steps=10)
    async for step in explorer.run(goal, context):
        await on_step(f"{step['tool'].replace('_', ' ').capitalize()}: {step['target']}")

    prompt = f"{goal}\n\nRepository:\n{context}\n\nObservations:\n{explorer.transcript}"
    problems: list[str] = []
    for _ in range(2):
        correction = "\n".join(f"- {p}" for p in problems)
        plan = await generate_structured(
            gateway,
            system=_SYSTEM,
            prompt=f"{prompt}\n\nFix these problems of your last plan:\n{correction}"
            if problems
            else prompt,
            schema=Plan,
            usage=usage,
        )
        problems = await _plan_problems(db, repo.id, plan)
        if not problems:
            return plan
    raise ValidationError(f"No valid plan could be created: {'; '.join(problems)}")


async def _plan_problems(db: AsyncSession, repository_id: uuid.UUID, plan: Plan) -> list[str]:
    files = plan.files
    problems = [f"{path} {why}" for path in files if (why := path_problem(path))]
    if len(files) > MAX_PLAN_FILES:
        problems.append(f"the plan touches {len(files)} files; the limit is {MAX_PLAN_FILES}")
    stmt = select(RepositoryFile.path).where(
        RepositoryFile.repository_id == repository_id, RepositoryFile.path.in_(files)
    )
    existing = set((await db.execute(stmt)).scalars())
    for path, action in files.items():
        if action == "create" and path in existing:
            problems.append(f"{path} already exists, so it cannot be created")
        elif action != "create" and path not in existing:
            problems.append(f"{path} does not exist, so it cannot be changed or deleted")
    return problems
