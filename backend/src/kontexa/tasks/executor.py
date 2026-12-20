"""Carry out an approved plan in an isolated checkout and verify the resulting patch."""

import asyncio
import hashlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.agent.context import repository_context
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.ai.structured import fence, generate_structured
from kontexa.analysis.diff import parse_diff
from kontexa.analysis.engine import syntax_error
from kontexa.core.config import Settings
from kontexa.core.secrets import find_secrets
from kontexa.database.models import Repository, Task
from kontexa.repositories.git import Git
from kontexa.sandbox.commands import detect_commands
from kontexa.sandbox.docker import CommandResult, DockerSandbox
from kontexa.tasks.edits import EditError, apply_changes, read_text, resolve
from kontexa.tasks.schemas import ChangeSet, Plan, PlanStep, RequirementCheck

logger = logging.getLogger(__name__)

MAX_REPAIRS = 3
MAX_EDIT_ATTEMPTS = 3
MAX_CONTEXT_FILE_CHARS = 60_000

_EDIT_SYSTEM = """You implement one step of an approved plan. Return edits whose search text is
copied exactly from the current file content and occurs only once there; include neighbouring lines
if needed. Use new_files only for files the plan creates. Write complete, working code in the style
of the surrounding code. Never leave placeholders, and change nothing the step does not need."""
_REPAIR_SYSTEM = """The tests failed after your change. Find the cause in the output and fix the
code. Do not weaken, skip or delete tests to make them pass; change a test only if the task
changes the behaviour it describes. Return edits whose search text is copied exactly from the
current file content and occurs only once there."""
_CHECK_SYSTEM = """You check a finished patch against its acceptance criteria. Judge only by the
patch. A criterion is met only if the patch shows it. Report real defects as concerns."""


class ExecutionError(Exception):
    """The plan could not be carried out; the message is shown to the user."""


@dataclass
class ExecutionOutcome:
    """The verified patch with its test history."""

    patch: str
    patch_hash: str
    files: list[dict]
    test_runs: list[dict]
    repair_attempts: int
    verification: dict
    problems: list[str] = field(default_factory=list)


class PlanExecutor:
    """Edits a checkout step by step, tests it, repairs it and verifies the result."""

    def __init__(
        self,
        db: AsyncSession,
        settings: Settings,
        gateway: AIGateway,
        task: Task,
        repo: Repository,
        plan: Plan,
        git: Git,
        report: Callable[[str], Awaitable[None]],
    ) -> None:
        self.db = db
        self.gateway = gateway
        self.task = task
        self.repo = repo
        self.plan = plan
        self.git = git
        self.report = report
        self.sandbox = DockerSandbox(settings)
        self.usage = UsageContext(db, task.workspace_id, task.created_by, "task")
        self.allowed = set(plan.files)
        self.test_runs: list[dict] = []

    async def run(self) -> ExecutionOutcome:
        """Execute all steps. `problems` is empty when the patch may be published."""
        context = await repository_context(self.db, self.repo)
        header = (
            f"{context}\n\nTask:\n{fence('task', f'{self.task.title}\n\n{self.task.description}')}"
            f"\n\nApproved plan:\n{fence('plan', self.plan.model_dump_json())}"
        )
        for number, step in enumerate(self.plan.steps, 1):
            await self.report(f"Step {number} of {len(self.plan.steps)}: {step.title}")
            await self._edit(header, self._step_prompt(step), _EDIT_SYSTEM)
        repairs = await self._test_and_repair(header)
        await self.report("Verifying the patch")
        return await self._verify(repairs)

    def _step_prompt(self, step: PlanStep) -> str:
        files = "\n".join(f"- {f.action} {f.path}: {f.reason}" for f in step.files)
        return f"Implement this step only: {step.title}\n{step.description}\nFiles:\n{files}"

    async def _current_files(self) -> str:
        """Present content of all planned files, read fresh because earlier steps changed them."""

        def read() -> list[str]:
            parts = []
            for path in sorted(self.allowed):
                target = resolve(self.git.root, path)
                if not target.is_file():
                    parts.append(f"{path}: does not exist")
                    continue
                content = read_text(target)
                if len(content) > MAX_CONTEXT_FILE_CHARS:
                    raise ExecutionError(f"{path} is too large for the agent to edit.")
                parts.append(fence(path, content))
            return parts

        try:
            return "\n\n".join(await asyncio.to_thread(read))
        except EditError as exc:
            raise ExecutionError(str(exc)) from exc

    async def _edit(self, header: str, instruction: str, system: str) -> None:
        """Ask for changes and apply them, returning errors to the model."""
        error = ""
        for _ in range(MAX_EDIT_ATTEMPTS):
            prompt = (
                f"{header}\n\nCurrent content of the planned files:\n{await self._current_files()}"
                f"\n\n{instruction}"
            )
            if error:
                prompt += f"\n\nYour last answer could not be applied:\n{error}"
            changes = await generate_structured(
                self.gateway,
                system=system,
                prompt=prompt,
                schema=ChangeSet,
                usage=self.usage,
                max_tokens=32_000,
            )
            try:
                await asyncio.to_thread(apply_changes, self.git.root, changes, self.allowed)
            except EditError as exc:
                error = str(exc)
                logger.info("Task %s: edit rejected: %s", self.task.id, error[:200])
                continue
            await self.report(changes.note)
            return
        raise ExecutionError(f"The generated edits could not be applied. {error[:500]}")

    async def _test_and_repair(self, header: str) -> int:
        repairs = 0
        while True:
            result = await self._run_tests()
            if result.status != "failed" or repairs == MAX_REPAIRS:
                return repairs
            if result.phase == "install":
                return repairs  # a dependency problem is not something edits can repair safely
            repairs += 1
            await self.report(f"Tests failed; repair {repairs} of {MAX_REPAIRS}")
            instruction = f"Test output:\n{fence('test output', result.output)}"
            await self._edit(header, instruction, _REPAIR_SYSTEM)

    async def _run_tests(self) -> CommandResult:
        commands = detect_commands(self.git.root, self.repo.settings)
        await self.report("Running the tests")
        results = await self.sandbox.run_tests(self.git.root, commands)
        self.test_runs.extend(r.to_dict() for r in results)
        last = results[-1]
        labels = {"not_run": "Tests were not run", "passed": "Tests passed"}
        await self.report(labels.get(last.status, f"Tests ended with: {last.status}"))
        return last

    async def _verify(self, repairs: int) -> ExecutionOutcome:
        await self.git.run("add", "--all")
        patch = await self.git.run("diff", "--cached", "--no-color", "--no-ext-diff", "--binary")
        if not patch.strip():
            raise ExecutionError("The steps produced no change.")
        changed = parse_diff(patch)
        names = (await self.git.run("diff", "--cached", "--name-only", "-z")).split("\0")
        outside = sorted({name for name in names if name} - self.allowed)
        added = {f.path: "\n".join(f.lines[n] for n in sorted(f.added)) for f in changed}
        secrets = [
            f"{path}: {match.kind}" for path, text in added.items() for match in find_secrets(text)
        ]
        syntax = await self._syntax_errors([f.path for f in changed])
        criteria = "\n".join(f"- {c}" for c in self.plan.acceptance_criteria)
        check = await generate_structured(
            self.gateway,
            system=_CHECK_SYSTEM,
            prompt=(
                f"Task:\n{fence('task', f'{self.task.title}\n\n{self.task.description}')}\n\n"
                f"Acceptance criteria:\n{criteria}\n\nPatch:\n{fence('patch', patch[:120_000])}"
            ),
            schema=RequirementCheck,
            usage=self.usage,
        )
        last = self.test_runs[-1]
        problems = [f"Changed outside the approved plan: {path}" for path in outside]
        problems += [f"Possible credential in {item}" for item in secrets]
        problems += [f"Syntax error in {item}" for item in syntax]
        if last["status"] in {"failed", "timeout"}:
            problems.append(
                "The dependencies could not be installed. "
                "Set the install command in the repository settings."
                if last["phase"] == "install"
                else f"The tests still fail after {repairs} repairs."
            )
        return ExecutionOutcome(
            patch=patch,
            patch_hash=hashlib.sha256(patch.encode("utf-8")).hexdigest(),
            files=[
                {
                    "path": f.path,
                    "action": self.plan.files.get(f.path, "modify"),
                    "additions": len(f.added),
                    "deletions": f.deletions,
                }
                for f in changed
            ],
            test_runs=self.test_runs,
            repair_attempts=repairs,
            verification={
                "scope": not outside,
                "secrets": not secrets,
                "syntax": not syntax,
                "tests": last["status"],
                **check.model_dump(),
            },
            problems=problems,
        )

    async def _syntax_errors(self, paths: list[str]) -> list[str]:
        """Files the patch broke. Files that did not parse before are not blamed on it."""
        errors = []
        for path in paths:
            target = self.git.root / path
            if not target.is_file():
                continue
            try:
                problem = syntax_error(path, read_text(target))
            except EditError:
                continue
            if problem is None:
                continue
            if self.plan.files.get(path) != "create":
                original = await self.git.run("show", f"HEAD:{path}")
                if syntax_error(path, original):
                    continue
            errors.append(f"{path}: {problem}")
        return errors
