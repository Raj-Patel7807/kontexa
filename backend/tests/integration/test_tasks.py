"""Agent tasks from description to draft pull request."""

import pytest
from sqlalchemy import text, update

from kontexa.database.models import TaskExecution
from kontexa.database.session import AsyncSessionLocal
from kontexa.sandbox.docker import CommandResult, DockerSandbox
from tests.integration.conftest import Platform

GUARD = "    if parts == 0:\n        raise ValueError('parts must not be zero')\n"
PLAN = {
    "summary": "Reject zero parts.",
    "approach": "Validate in divide().",
    "steps": [
        {
            "title": "Validate parts",
            "description": "Raise ValueError",
            "files": [
                {"path": "calc/ops.py", "action": "modify", "reason": "validation"},
                {"path": "tests/test_zero.py", "action": "create", "reason": "coverage"},
            ],
        }
    ],
    "acceptance_criteria": ["divide(1, 0) raises ValueError"],
    "test_strategy": "Unit test",
    "risks": [],
    "assumptions": [],
}


def edit(search: str = "    return total / parts\n", replace: str | None = None) -> dict:
    return {
        "edits": [
            {
                "path": "calc/ops.py",
                "search": search,
                "replace": GUARD + search if replace is None else replace,
            }
        ],
        "new_files": [
            {
                "path": "tests/test_zero.py",
                "content": "import pytest\n\nfrom calc.ops import divide\n\n\n"
                "def test_zero():\n    with pytest.raises(ValueError):\n        divide(1, 0)\n",
            }
        ],
        "deleted_files": [],
        "note": "Added validation",
    }


CHECK = {
    "criteria": [
        {"criterion": "divide(1, 0) raises ValueError", "met": True, "explanation": "guard"}
    ],
    "concerns": [],
}


async def _planned(platform: Platform) -> tuple[str, dict]:
    """Create a task and let the worker plan it."""
    repo = await platform.add_repository()
    platform.ai.script |= {
        "Plan": [PLAN],
        "ChangeSet": [edit()],
        "RequirementCheck": [CHECK],
    }
    body = {
        "repository_id": repo.split("/")[-1],
        "title": "Handle zero parts",
        "description": "divide must raise ValueError for zero parts",
    }
    task = await platform.call("POST", "/tasks", 201, json=body)
    await platform.work()
    task = await platform.call("GET", f"/tasks/{task['id']}")
    assert task["status"] == "plan_review", task["error"]
    return f"/tasks/{task['id']}", task


async def _approve(platform: Platform, path: str, task: dict) -> dict:
    await platform.call(
        "POST", f"{path}/approve-plan", json={"plan_hash": task["plan"]["plan_hash"]}
    )
    await platform.work()
    return await platform.call("GET", path)


async def test_task_becomes_a_draft_pull_request(platform: Platform) -> None:
    path, task = await _planned(platform)
    assert platform.github.branches("octo/calc") == ["main"]
    task = await _approve(platform, path, task)
    assert task["status"] == "ready", task["error"]
    execution = task["execution"]
    assert "+        raise ValueError" in execution["patch"]
    assert execution["verification"]["tests"] == "not_run"
    assert {f["path"] for f in execution["files"]} == {"calc/ops.py", "tests/test_zero.py"}
    assert platform.github.branches("octo/calc") == ["main"], "nothing is pushed before approval"

    publish = {"patch_hash": execution["patch_hash"]}
    await platform.call("POST", f"{path}/publish", 422, json=publish)  # GitHub is not connected
    await platform.connect_github()
    await platform.call("POST", f"{path}/publish", 409, json={"patch_hash": "0" * 64})
    await platform.call("POST", f"{path}/publish", json=publish)
    await platform.work()
    task = await platform.call("GET", path)
    assert task["status"] == "completed", task["error"]
    pull = platform.github.pulls[0]
    assert pull["draft"] is True and pull["head"]["ref"] == task["branch_name"]
    assert "Not run" in pull["body"]
    assert "raise ValueError" in platform.github.show("octo/calc", task["branch_name"])
    assert [a["action"] for a in task["approvals"]] == ["plan", "publish"]


async def test_publishing_twice_is_harmless(platform: Platform) -> None:
    path, task = await _planned(platform)
    await platform.connect_github()
    task = await _approve(platform, path, task)
    publish = {"patch_hash": task["execution"]["patch_hash"]}
    await platform.call("POST", f"{path}/publish", json=publish)
    await platform.work()
    async with AsyncSessionLocal() as db:  # as if the worker died before saving the result
        await db.execute(text("UPDATE tasks SET status = 'publishing'"))
        await db.execute(text("UPDATE jobs SET status = 'queued' WHERE kind = 'task.publish'"))
        await db.commit()
    await platform.work()
    assert (await platform.call("GET", path))["status"] == "completed"
    assert len(platform.github.pulls) == 1


async def test_feedback_creates_a_new_plan_version(platform: Platform) -> None:
    path, task = await _planned(platform)
    old_hash = task["plan"]["plan_hash"]
    platform.ai.script["Plan"] = [PLAN | {"summary": "Second plan."}]
    await platform.call("POST", f"{path}/request-changes", json={"feedback": "Use a subclass"})
    await platform.work()
    task = await platform.call("GET", path)
    assert task["plan"]["version"] == 2
    assert "Use a subclass" in platform.ai.prompt("Plan")
    await platform.call("POST", f"{path}/approve-plan", 409, json={"plan_hash": old_hash})


async def test_invalid_plans_are_corrected_or_rejected(platform: Platform) -> None:
    repo = await platform.add_repository()
    files = [
        {"path": ".github/workflows/ci.yml", "action": "create", "reason": "x"},
        {"path": "calc/missing.py", "action": "modify", "reason": "x"},
    ]
    bad = PLAN | {"steps": [PLAN["steps"][0] | {"files": files}]}
    platform.ai.script["Plan"] = [bad, PLAN]
    body = {"repository_id": repo.split("/")[-1], "title": "t", "description": "d"}
    task = await platform.call("POST", "/tasks", 201, json=body)
    await platform.work()
    assert (await platform.call("GET", f"/tasks/{task['id']}"))["status"] == "plan_review"
    prompt = platform.ai.prompt("Plan")
    assert "is protected" in prompt and "calc/missing.py does not exist" in prompt

    platform.ai.script["Plan"] = [bad]
    task = await platform.call("POST", "/tasks", 201, json=body)
    await platform.work()
    task = await platform.call("GET", f"/tasks/{task['id']}")
    assert task["status"] == "failed" and "No valid plan" in task["error"]


async def test_edits_outside_the_plan_are_refused(platform: Platform) -> None:
    path, task = await _planned(platform)
    outside = edit() | {"new_files": [{"path": "calc/evil.py", "content": "x = 1\n"}]}
    platform.ai.script["ChangeSet"] = [outside]
    task = await _approve(platform, path, task)
    assert task["status"] == "failed"
    assert "not part of the approved plan" in task["error"]
    assert task["execution"]["patch"] is None


async def test_unmatched_edits_are_retried_with_the_error(platform: Platform) -> None:
    path, task = await _planned(platform)
    platform.ai.script["ChangeSet"] = [edit("    return nothing\n"), edit()]
    task = await _approve(platform, path, task)
    assert task["status"] == "ready", task["error"]
    assert "the search text was not found" in platform.ai.prompt("ChangeSet")


async def test_patches_with_credentials_or_syntax_errors_do_not_pass(platform: Platform) -> None:
    path, task = await _planned(platform)
    broken = edit(replace="    return (total /\n    key = 'ghp_" + "Z9" * 18 + "'\n")
    platform.ai.script["ChangeSet"] = [broken]
    task = await _approve(platform, path, task)
    assert task["status"] == "failed"
    assert "Possible credential in calc/ops.py" in task["error"]
    assert "Syntax error in calc/ops.py" in task["error"]
    publish = {"patch_hash": task["execution"]["patch_hash"]}
    await platform.connect_github()
    await platform.call("POST", f"{path}/publish", 409, json=publish)


async def test_failing_tests_are_repaired(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = ["failed", "passed"]

    async def run_tests(self: DockerSandbox, root: object, plan: object) -> list[CommandResult]:
        return [CommandResult("test", "pytest", outcomes.pop(0), 1, 10, "AssertionError: 42")]

    monkeypatch.setattr(DockerSandbox, "run_tests", run_tests)
    path, task = await _planned(platform)
    repair = {
        "edits": [{"path": "calc/ops.py", "search": "must not be zero", "replace": "must be > 0"}],
        "new_files": [],
        "deleted_files": [],
        "note": "Fixed the message",
    }
    platform.ai.script["ChangeSet"] = [edit(), repair]
    task = await _approve(platform, path, task)
    assert task["status"] == "ready", task["error"]
    assert task["execution"]["repair_attempts"] == 1
    assert task["execution"]["verification"]["tests"] == "passed"
    assert "AssertionError: 42" in platform.ai.prompt("ChangeSet")


async def test_tests_that_keep_failing_block_publishing(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def run_tests(self: DockerSandbox, root: object, plan: object) -> list[CommandResult]:
        return [CommandResult("test", "pytest", "failed", 1, 10, "boom")]

    monkeypatch.setattr(DockerSandbox, "run_tests", run_tests)
    path, task = await _planned(platform)
    extra = edit() | {"edits": []}
    platform.ai.script["ChangeSet"] = [edit(), extra]
    task = await _approve(platform, path, task)
    assert task["status"] == "failed"
    assert task["execution"]["repair_attempts"] == 3
    assert "still fail" in task["error"]


async def test_cancelled_task_stops_the_worker(platform: Platform) -> None:
    path, task = await _planned(platform)
    await platform.call(
        "POST", f"{path}/approve-plan", json={"plan_hash": task["plan"]["plan_hash"]}
    )
    await platform.call("POST", f"{path}/cancel")
    await platform.work()
    task = await platform.call("GET", path)
    assert task["status"] == "cancelled" and task["execution"] is None
    await platform.call("POST", f"{path}/cancel", 409)


async def test_execution_restarts_after_a_worker_crash(platform: Platform) -> None:
    path, task = await _planned(platform)
    await platform.call(
        "POST", f"{path}/approve-plan", json={"plan_hash": task["plan"]["plan_hash"]}
    )
    async with AsyncSessionLocal() as db:  # claimed by a worker that died
        await db.execute(
            text(
                "UPDATE jobs SET status = 'running', attempts = 1, locked_by = 'dead', "
                "lease_expires_at = now() - interval '1 minute' WHERE kind = 'task.execute'"
            )
        )
        await db.commit()
    await platform.work()
    assert (await platform.call("GET", path))["status"] == "ready"


async def test_changed_patch_is_not_published(platform: Platform) -> None:
    path, task = await _planned(platform)
    await platform.connect_github()
    task = await _approve(platform, path, task)
    publish = {"patch_hash": task["execution"]["patch_hash"]}
    await platform.call("POST", f"{path}/publish", json=publish)
    async with AsyncSessionLocal() as db:
        await db.execute(update(TaskExecution).values(patch="tampered"))
        await db.commit()
    await platform.work()
    task = await platform.call("GET", path)
    assert task["status"] == "ready" and "differs from the approved" in task["error"]
    assert platform.github.pulls == []


async def test_tasks_from_issues_and_findings(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.script["Plan"] = [PLAN]
    platform.github.issues[7] = {"number": 7, "title": "Zero crash", "body": "divide(1, 0)"}
    body = {"repository_id": repo.split("/")[-1], "issue_number": 7}
    task = await platform.call("POST", "/tasks", 201, json=body)
    assert task["title"] == "Zero crash" and task["source"] == "issue"
    missing = {"repository_id": repo.split("/")[-1], "finding_id": task["id"]}
    await platform.call("POST", "/tasks", 404, json=missing)
    await platform.call("POST", "/tasks", 422, json={"repository_id": repo.split("/")[-1]})


async def test_members_cannot_approve(platform: Platform) -> None:
    path, task = await _planned(platform)
    workspace, owner = platform.workspace, platform.email
    await platform.sign_up("dev@example.com")
    await platform.sign_in(owner)
    await platform.call(
        "POST", "/members", 201, json={"email": "dev@example.com", "role": "member"}
    )
    await platform.sign_in("dev@example.com")
    platform.workspace = workspace
    await platform.call(
        "POST", f"{path}/approve-plan", 403, json={"plan_hash": task["plan"]["plan_hash"]}
    )
    await platform.call("POST", f"{path}/publish", 403, json={"patch_hash": "0" * 64})
