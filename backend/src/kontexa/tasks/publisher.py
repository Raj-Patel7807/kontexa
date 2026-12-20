"""Push an approved patch to a new branch and open a draft pull request."""

import hashlib
import re

from kontexa.core.config import Settings
from kontexa.core.exceptions import ValidationError
from kontexa.database.models import Repository, Task, TaskExecution, TaskPlan
from kontexa.github.client import GitHubClient
from kontexa.repositories.git import checkout
from kontexa.tasks.schemas import Plan


def branch_name(task: Task, execution: TaskExecution) -> str:
    """A new branch per execution, so publishing never rewrites an existing one."""
    slug = re.sub(r"[^a-z0-9]+", "-", task.title.lower()).strip("-")[:40].strip("-")
    return f"kontexa/{str(task.id)[:8]}-{execution.number}-{slug or 'task'}"


async def publish(
    settings: Settings,
    github: GitHubClient,
    token: str,
    repo: Repository,
    task: Task,
    plan: TaskPlan,
    execution: TaskExecution,
    approved_hash: str,
) -> tuple[str, int, str]:
    """Publish exactly the approved patch. Returns (branch, pull request number, URL).

    Safe to repeat: the commit is deterministic and an existing pull request is reused.
    """
    patch = execution.patch or ""
    if hashlib.sha256(patch.encode("utf-8")).hexdigest() != approved_hash:
        raise ValidationError("The patch differs from the approved one, so it was not published.")
    branch = branch_name(task, execution)
    async with checkout(settings, repo.full_name, commit=plan.base_commit, token=token) as git:
        await git.run("apply", "--index", "--whitespace=nowarn", "-", stdin=patch)
        # Fixed dates give a repeated attempt the same commit id, which makes the push a no-op.
        date = f"{int(execution.started_at.timestamp())} +0000"
        message = f"{task.title}\n\n{plan.content['summary']}"
        if task.issue_number:
            message += f"\n\nRefs #{task.issue_number}"
        await git.run(
            "-c",
            "user.name=Kontexa",
            "-c",
            "user.email=kontexa@users.noreply.github.com",
            "commit",
            "--quiet",
            f"--date={date}",
            "--file=-",
            stdin=message,
            extra_env={"GIT_COMMITTER_DATE": date},
        )
        await git.run("push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
    pull = await github.find_pull_by_head(repo.full_name, branch)
    if pull is None:
        pull = await github.create_draft_pull(
            repo.full_name,
            title=task.title,
            body=_body(task, Plan(**plan.content), execution),
            head=branch,
            base=repo.branch,
        )
    return branch, int(pull["number"]), str(pull["html_url"])


def _body(task: Task, plan: Plan, execution: TaskExecution) -> str:
    verification = execution.verification or {}
    tests = {
        "passed": "Passed in an isolated container.",
        "not_run": "Not run. Please run the test suite before merging.",
    }.get(verification.get("tests", ""), f"Result: {verification.get('tests')}.")
    criteria = "\n".join(
        f"- [{'x' if c['met'] else ' '}] {c['criterion']}" for c in verification["criteria"]
    )
    sections = [
        plan.summary,
        "## Changes\n" + "\n".join(f"- **{s.title}**: {s.description}" for s in plan.steps),
        f"## Acceptance criteria\n{criteria}",
        f"## Tests\n{tests}",
    ]
    if concerns := verification.get("concerns"):
        sections.append("## Please check\n" + "\n".join(f"- {c}" for c in concerns))
    if task.issue_number:
        sections.append(f"Closes #{task.issue_number}")
    sections.append("_Created with Kontexa from an approved plan. A person must review it._")
    return "\n\n".join(sections)
