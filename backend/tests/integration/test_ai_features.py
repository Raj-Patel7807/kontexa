"""Chat, analyses and reviews."""

import pytest

from kontexa.ai.exceptions import AIProviderUnavailableError
from tests.integration.conftest import Platform

DIFF = """diff --git a/calc/ops.py b/calc/ops.py
--- a/calc/ops.py
+++ b/calc/ops.py
@@ -4,2 +4,6 @@ def divide(total, parts):
     \"\"\"Split a total into equal parts.\"\"\"
     return total / parts
+
+def run(command):
+    return eval(command)
+
"""


def finding(**changes: object) -> dict:
    return {
        "path": "calc/ops.py",
        "start_line": 6,
        "end_line": 6,
        "severity": "high",
        "category": "bug",
        "title": "Division by zero",
        "description": "parts can be 0",
        "suggestion": "Validate parts",
        "confidence": 0.9,
    } | changes


async def test_chat_grounds_and_verifies_its_citations(platform: Platform) -> None:
    repo = await platform.add_repository()
    await platform.call("POST", f"{repo}/memories", 201, json={"content": "Money uses Decimal."})
    events = await platform.chat(repo, "How does divide split a total?")
    kinds = [kind for kind, _ in events]
    assert kinds[0] == "meta" and kinds[-1] == "done" and "delta" in kinds
    done = events[-1][1]
    assert [c["path"] for c in done["citations"]] == ["calc/ops.py"]
    assert "missing.py (unverified)" in done["content"]
    prompt = platform.ai.prompt("text")
    assert "return total / parts" in prompt and "Money uses Decimal." in prompt

    conversation = events[0][1]["conversation_id"]
    await platform.chat(repo, "And who calls it?", conversation_id=conversation)
    saved = await platform.call("GET", f"{repo}/conversations/{conversation}")
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"] * 2
    assert len(await platform.call("GET", f"{repo}/conversations")) == 1
    usage = await platform.call("GET", "/usage")
    assert {row["purpose"] for row in usage} >= {"chat", "index", "search"}
    await platform.call("DELETE", f"{repo}/conversations/{conversation}", 204)


async def test_agent_chat_explores_with_tools(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.script["AgentAction"] = [
        {"reason": "Find it", "tool": "find_references", "query": "divide"},
        {"reason": "Read it", "tool": "read_file", "path": "calc/ops.py"},
        {"reason": "Bad path", "tool": "read_file", "path": "../../etc/passwd"},
        {"reason": "Done", "tool": "finish"},
    ]
    events = await platform.chat(repo, "Who uses divide?", mode="agent")
    assert [d["tool"] for k, d in events if k == "step"] == [
        "find_references",
        "read_file",
        "read_file",
    ]
    prompt = platform.ai.prompt("text")
    assert "Invoice.installments calls divide" in prompt
    assert "is not an indexed file" in prompt
    assert events[-1][1]["citations"][0]["path"] == "calc/ops.py"


async def test_chat_reports_provider_failures_and_keeps_the_question(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.error = AIProviderUnavailableError("secret detail", provider="mock")
    events = await platform.chat(repo, "Hello?")
    assert events[-1][0] == "error"
    assert "secret detail" not in str(events[-1])
    saved = await platform.call("GET", f"{repo}/conversations/{events[0][1]['conversation_id']}")
    assert saved["messages"][0]["content"] == "Hello?"
    assert saved["messages"][1]["error"]


async def test_conversations_are_private(platform: Platform) -> None:
    repo = await platform.add_repository()
    events = await platform.chat(repo, "Hello?")
    workspace, owner = platform.workspace, platform.email
    await platform.sign_up("admin@example.com")
    await platform.sign_in(owner)
    await platform.call(
        "POST", "/members", 201, json={"email": "admin@example.com", "role": "admin"}
    )
    await platform.sign_in("admin@example.com")
    platform.workspace = workspace
    assert await platform.call("GET", f"{repo}/conversations") == []
    await platform.call("GET", f"{repo}/conversations/{events[0][1]['conversation_id']}", 404)


async def _analyse(platform: Platform, repo: str, kind: str, **target: object) -> dict:
    run = await platform.call(
        "POST", f"{repo}/analyses", 202, json={"kind": kind, "target": target}
    )
    await platform.work()
    return await platform.call("GET", f"{repo}/analyses/{run['id']}")


async def test_bug_detection_merges_rules_and_model_and_drops_bad_lines(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.script["FindingList"] = [
        {"findings": [finding(), finding(start_line=900, end_line=901), finding(confidence=0.1)]}
    ]
    run = await _analyse(platform, repo, "bugs", path="calc/ops.py")
    assert run["status"] == "done", run["error"]
    assert [f["title"] for f in run["findings"]] == ["Division by zero"]
    assert run["result"]["discarded"] == 2
    assert "Invoice.installments" in platform.ai.prompt("FindingList")

    found = run["findings"][0]
    platform.ai.script["AgentAction"] = [
        {"reason": "Read it", "tool": "read_file", "path": "calc/ops.py"},
        {"reason": "Done", "tool": "finish"},
    ]
    platform.ai.script["Investigation"] = [
        {
            "verdict": "confirmed",
            "summary": "No check",
            "root_cause": "parts is not validated",
            "evidence": ["Direct division [calc/ops.py:6-6]"],
            "fix": "Raise ValueError",
        }
    ]
    await platform.call("POST", f"{repo}/findings/{found['id']}/investigate", 202)
    await platform.work()
    run = await platform.call("GET", f"{repo}/analyses/{run['id']}")
    investigation = run["findings"][0]["investigation"]
    assert investigation["verdict"] == "confirmed"
    assert investigation["citations"][0]["start_line"] == 6

    await platform.call("PATCH", f"{repo}/findings/{found['id']}", json={"status": "dismissed"})
    assert (await platform.call("GET", "/overview"))["open_findings"] == {}


async def test_explain_a_symbol(platform: Platform) -> None:
    repo = await platform.add_repository()
    symbol = (await platform.call("GET", f"{repo}/symbols", params={"q": "divide"}))[0]
    part = {"name": "divide", "explanation": "Divides"}
    platform.ai.script["Explanation"] = [
        {
            "summary": "Splits totals",
            "responsibilities": ["Division"],
            "flow": ["Divide"],
            "key_parts": [
                part | {"start_line": 4, "end_line": 6},
                part | {"start_line": 50, "end_line": 60},
            ],
            "dependencies": [],
            "used_by": ["Invoice"],
            "caveats": ["Zero"],
        }
    ]
    run = await _analyse(platform, repo, "explain", path="calc/ops.py", symbol_id=symbol["id"])
    assert run["result"]["lines"] == [4, 6]
    assert len(run["result"]["key_parts"]) == 1
    assert "def multiply" not in platform.ai.prompt("Explanation").split("Relations")[0]


async def test_generated_tests_are_syntax_checked(platform: Platform) -> None:
    repo = await platform.add_repository()
    answer = {
        "test_path": "tests/test_more.py",
        "code": "def test_x(:\n",
        "cases": [{"name": "test_x", "covers": "x"}],
        "notes": [],
    }
    platform.ai.script["GeneratedTests"] = [answer]
    run = await _analyse(platform, repo, "tests", path="calc/ops.py")
    assert run["result"]["framework"] == "pytest"
    assert run["result"]["syntax_error"]
    assert "assert divide(6, 3) == 2" in platform.ai.prompt("GeneratedTests")


def _review(*findings: dict) -> dict:
    return {
        "summary": "Adds run()",
        "risk": "high",
        "strengths": [],
        "missing_tests": ["run"],
        "findings": list(findings),
    }


async def test_review_of_a_pasted_diff(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.script["ReviewResult"] = [
        _review(finding(start_line=7, end_line=80), finding(path="other.py"))
    ]
    run = await _analyse(platform, repo, "review", diff=DIFF)
    assert run["status"] == "done", run["error"]
    by_title = {f["title"]: f for f in run["findings"]}
    assert by_title["Division by zero"]["end_line"] == 9  # trimmed to the diff
    assert by_title["eval() runs dynamic code"]["source"] == "static"
    assert run["result"]["discarded"] == 1
    await platform.call("POST", f"{repo}/analyses/{run['id']}/publish", 422)


async def test_pull_request_review_is_published_once(platform: Platform) -> None:
    repo = await platform.add_repository()
    await platform.connect_github()
    pull = platform.github.add_pull("Add run", "feature")
    platform.github.diffs[1] = DIFF
    platform.ai.script["ReviewResult"] = [_review(finding(start_line=8, end_line=8))]
    run = await _analyse(platform, repo, "review", pull=1)
    assert run["status"] == "done", run["error"]
    assert run["commit_sha"] == pull["head"]["sha"]
    publish = f"{repo}/analyses/{run['id']}/publish"
    assert "pull/1" in (await platform.call("POST", publish))["url"]
    assert platform.github.reviews[0]["event"] == "COMMENT"
    assert platform.github.reviews[0]["comments"][0]["path"] == "calc/ops.py"
    await platform.call("POST", publish, 409)


@pytest.mark.parametrize("target", [{}, {"pull": 1, "diff": "x"}])
async def test_review_needs_exactly_one_target(platform: Platform, target: dict) -> None:
    repo = await platform.add_repository()
    body = {"kind": "review", "target": target}
    await platform.call("POST", f"{repo}/analyses", 422, json=body)


async def test_failed_analysis_shows_a_safe_error(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.script["FindingList"] = [{"unexpected": True}]
    run = await _analyse(platform, repo, "bugs", path="calc/ops.py")
    assert run["status"] == "failed"
    assert "unexpected format" in run["error"]
