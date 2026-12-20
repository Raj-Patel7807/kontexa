"""Connecting, indexing, browsing and searching a repository."""

import hashlib
import hmac
import json

from sqlalchemy import select, text

from kontexa.ai.exceptions import AIProviderUnavailableError
from kontexa.database.models import CodeChunk, GitHubConnection, RepositoryFile
from kontexa.database.session import AsyncSessionLocal
from tests.integration.conftest import Platform, parse_events


async def test_connect_index_and_browse(platform: Platform) -> None:
    repo = await platform.add_repository()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "ready", data["index_error"]
    assert data["index_warning"] is None
    assert data["language"] == "python"

    paths = [f["path"] for f in await platform.call("GET", f"{repo}/files")]
    assert "calc/ops.py" in paths
    assert not any("node_modules" in p for p in paths)

    file = await platform.call("GET", f"{repo}/file", params={"path": "calc/invoice.py"})
    assert file["imports"] == ["calc/ops.py"]
    names = [s["qualified_name"] for s in file["symbols"]]
    assert names == ["Invoice", "Invoice.__init__", "Invoice.total", "Invoice.installments"]
    web = await platform.call("GET", f"{repo}/file", params={"path": "web/format.ts"})
    assert web["imported_by"] == ["web/app.ts"]

    hit = (await platform.call("GET", f"{repo}/symbols", params={"q": "divide"}))[0]
    detail = await platform.call("GET", f"{repo}/symbols/{hit['id']}")
    assert {c["name"] for c in detail["callers"]} == {"Invoice.installments", "test_divide"}


async def test_credentials_in_code_are_not_stored(platform: Platform) -> None:
    await platform.add_repository()
    async with AsyncSessionLocal() as db:
        leaked = await db.execute(
            select(CodeChunk.id).where(CodeChunk.content.contains("ghp_a1B2"))
        )
        assert leaked.first() is None
        stored = await db.execute(
            select(RepositoryFile.content).where(RepositoryFile.path == "config/settings.py")
        )
        assert "[REDACTED]" in stored.scalar_one()


async def test_sync_only_processes_changed_files(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.ai.embedded.clear()
    platform.github.commit(
        "octo/calc",
        {
            "calc/ops.py": "def divide(total, parts):\n    return total // parts\n",
            "web/format.ts": None,
        },
    )
    await platform.call("POST", f"{repo}/sync")
    await platform.work()

    assert platform.ai.embedded and all("calc/ops.py" in t for t in platform.ai.embedded)
    paths = [f["path"] for f in await platform.call("GET", f"{repo}/files")]
    assert "web/format.ts" not in paths
    # Edges from unchanged files point at the re-created symbol.
    hit = (await platform.call("GET", f"{repo}/symbols", params={"q": "divide"}))[0]
    detail = await platform.call("GET", f"{repo}/symbols/{hit['id']}")
    assert "Invoice.installments" in {c["name"] for c in detail["callers"]}
    assert await platform.call("GET", f"{repo}/symbols", params={"q": "multiply"}) == []

    platform.ai.embedded.clear()
    await platform.call("POST", f"{repo}/sync")
    await platform.work()
    assert platform.ai.embedded == []


async def test_index_survives_an_ai_outage_and_completes_later(platform: Platform) -> None:
    platform.ai.embedding_error = AIProviderUnavailableError("down", provider="mock")
    repo = await platform.add_repository()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "ready"
    assert "no embedding" in data["index_warning"]
    found = await platform.call("GET", f"{repo}/search", params={"q": "split total into parts"})
    assert found["degraded"] is True
    assert found["results"][0]["path"] == "calc/ops.py"

    platform.ai.embedding_error = None
    await platform.call("POST", f"{repo}/sync")
    await platform.work()
    assert (await platform.call("GET", repo))["index_warning"] is None
    found = await platform.call("GET", f"{repo}/search", params={"q": "split total into parts"})
    assert found["degraded"] is False
    assert "vector" in found["results"][0]["reasons"]


async def test_failed_index_is_reported(platform: Platform) -> None:
    repo = await platform.call("POST", "/repositories", 201, json={"full_name": "octo/calc"})
    (platform.github.root / "octo" / "calc.git").rename(platform.github.root / "gone.git")
    while await platform.worker.run_once():
        async with AsyncSessionLocal() as db:  # do not wait for the retry delay
            await db.execute(text("UPDATE jobs SET run_after = now() WHERE status = 'queued'"))
            await db.commit()
    data = await platform.call("GET", f"/repositories/{repo['id']}")
    assert data["index_status"] == "failed"
    assert "git fetch failed" in data["index_error"]


async def test_unknown_and_duplicate_repositories_are_rejected(platform: Platform) -> None:
    await platform.call("POST", "/repositories", 404, json={"full_name": "octo/none"})
    await platform.call("POST", "/repositories", 422, json={"full_name": "../etc"})
    await platform.call("POST", "/repositories", 201, json={"full_name": "octo/calc"})
    await platform.call("POST", "/repositories", 409, json={"full_name": "octo/calc"})


async def test_switching_the_branch_reindexes(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.github.commit("octo/calc", {"calc/extra.py": "def extra():\n    pass\n"}, "dev")
    assert "dev" in await platform.call("GET", f"{repo}/branches")
    await platform.call("PATCH", repo, 422, json={"branch": "missing"})
    await platform.call("PATCH", repo, json={"branch": "dev"})
    await platform.work()
    assert await platform.call("GET", f"{repo}/symbols", params={"q": "extra"})


async def test_github_token_is_encrypted_and_used(platform: Platform) -> None:
    assert (await platform.call("GET", "/github"))["connected"] is False
    await platform.call("GET", "/repositories/available", 422)
    await platform.connect_github()
    assert (await platform.call("GET", "/github"))["account"] == "octo"
    assert (await platform.call("GET", "/repositories/available"))[0]["full_name"] == "octo/calc"
    assert platform.github.calls[-1][2] == "Bearer gho_" + "t" * 36
    async with AsyncSessionLocal() as db:
        stored = (await db.execute(select(GitHubConnection.encrypted_token))).scalar_one()
        assert "gho_" not in stored
    await platform.call("DELETE", "/github", 204)
    assert (await platform.call("GET", "/github"))["connected"] is False


async def _deliver(platform: Platform, event: str, payload: dict, delivery: str) -> dict:
    body = json.dumps(payload).encode()
    signature = hmac.new(b"webhook-secret", body, hashlib.sha256).hexdigest()
    response = await platform.client.post(
        "/api/v1/webhooks/github",
        content=body,
        headers={
            "x-github-event": event,
            "x-github-delivery": delivery,
            "x-hub-signature-256": f"sha256={signature}",
        },
    )
    assert response.status_code == 202, response.text
    return response.json()


async def test_push_webhook_syncs_once(platform: Platform) -> None:
    repo = await platform.add_repository()
    platform.github.commit("octo/calc", {"calc/new.py": "def brand_new():\n    pass\n"})
    push = {"ref": "refs/heads/main", "repository": {"full_name": "octo/calc"}}
    assert (await _deliver(platform, "push", push, "1"))["result"] == "queued"
    assert (await _deliver(platform, "push", push, "1"))["result"] == "duplicate"
    other = push | {"ref": "refs/heads/other"}
    assert (await _deliver(platform, "push", other, "2"))["result"] == "ignored"
    assert await platform.work() == 1
    assert await platform.call("GET", f"{repo}/symbols", params={"q": "brand_new"})

    unsigned = await platform.client.post(
        "/api/v1/webhooks/github",
        json=push,
        headers={"x-github-event": "push", "x-github-delivery": "3"},
    )
    assert unsigned.status_code == 401


async def test_event_stream_resumes_after_the_last_event(platform: Platform, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr("kontexa.api.activity.MAX_STREAM_SECONDS", 0.2)
    monkeypatch.setattr("kontexa.api.activity.POLL_SECONDS", 0.1)
    await platform.add_repository()
    url = f"/api/v1/workspaces/{platform.workspace}/events"
    events = parse_events((await platform.client.get(url, params={"after": 0})).text)
    types = [data["type"] for kind, data in events if kind == "update"]
    assert types[0] == "repository.queued" and types[-1] == "repository.indexed"
    last = events[-1][1]["id"]
    resumed = await platform.client.get(url, headers={"last-event-id": str(last)})
    assert [kind for kind, _ in parse_events(resumed.text)] == ["ready"]


async def test_removing_a_repository_deletes_its_index(platform: Platform) -> None:
    repo = await platform.add_repository()
    await platform.call("DELETE", repo, 204)
    await platform.call("GET", repo, 404)
    async with AsyncSessionLocal() as db:
        assert (await db.execute(select(CodeChunk.id))).first() is None
