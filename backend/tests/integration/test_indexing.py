"""The index life cycle: progress, stopping, resuming, retries and rate limits."""

import asyncio

import pytest
from sqlalchemy import select, text, update

from kontexa.ai.exceptions import AIRateLimitError
from kontexa.database.models import CodeChunk, Job, Repository
from kontexa.database.session import AsyncSessionLocal
from kontexa.repositories import indexer
from kontexa.worker.main import Worker
from tests.integration.conftest import Platform


async def connect(platform: Platform) -> tuple[str, str]:
    """Connect the sample repository without running the worker."""
    repo = await platform.call("POST", "/repositories", 201, json={"full_name": "octo/calc"})
    return repo["id"], f"/repositories/{repo['id']}"


async def jobs(repository_id: str) -> list[str]:
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Job.status)
            .where(Job.dedupe_key == f"index:{repository_id}")
            .order_by(Job.created_at)
        )
        return list(rows.scalars())


async def embedded_chunks(repository_id: str) -> int:
    async with AsyncSessionLocal() as db:
        stmt = (
            select(text("count(*)"))
            .select_from(CodeChunk)
            .where(CodeChunk.repository_id == repository_id, CodeChunk.embedding.is_not(None))
        )
        return (await db.execute(stmt)).scalar_one()


async def test_progress_is_stored_with_real_counts(platform: Platform) -> None:
    repo_id, repo = await connect(platform)
    queued = await platform.call("GET", repo)
    assert queued["index_status"] == "queued"
    assert queued["index_progress"]["queued_at"]

    await platform.work()
    data = await platform.call("GET", repo)
    progress = data["index_progress"]
    assert data["index_status"] == "ready"
    assert progress["files_total"] == progress["files_changed"] == progress["files_parsed"]
    assert progress["files_total"] == data["file_count"]
    assert progress["chunks_total"] == progress["chunks_embedded"] == data["chunk_count"]
    assert progress["finished_at"] and progress["stage"] is None
    assert await jobs(repo_id) == ["succeeded"]

    # An unchanged commit is recognised without reading or embedding anything.
    platform.ai.embedded.clear()
    await platform.call("POST", f"{repo}/sync")
    await platform.work()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "ready" and platform.ai.embedded == []


async def test_stopping_a_queued_index_withdraws_the_job(platform: Platform) -> None:
    repo_id, repo = await connect(platform)
    stopped = await platform.call("POST", f"{repo}/cancel")
    assert stopped["index_status"] == "cancelled"
    assert await platform.work() == 0
    assert await jobs(repo_id) == ["cancelled"]

    # Stopping twice or stopping an idle index is refused, not silently accepted.
    await platform.call("POST", f"{repo}/cancel", 409)

    await platform.call("POST", f"{repo}/sync")
    await platform.work()
    assert (await platform.call("GET", repo))["index_status"] == "ready"


async def test_a_running_index_stops_and_resumes_where_it_stopped(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(platform.ai, "max_embedding_batch", 1)
    monkeypatch.setattr(platform.settings, "index_embed_concurrency", 1)
    repo_id, repo = await connect(platform)
    calls = 0

    async def stop_after_two_batches() -> None:
        nonlocal calls
        calls += 1
        if calls == 2:
            assert (await platform.call("POST", f"{repo}/cancel"))["index_status"] == "cancelling"
            # A sync while it is stopping would start a run that the worker then cancels.
            await platform.call("POST", f"{repo}/sync", 409)

    platform.ai.before_embed = stop_after_two_batches
    await platform.work()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "cancelled"
    assert await jobs(repo_id) == ["cancelled"]
    # The code index was committed before embedding began and stays browsable.
    assert data["file_count"] > 0 and data["chunk_count"] > 2
    assert data["index_progress"]["stage"] == "embedding"
    assert await embedded_chunks(repo_id) == 2

    platform.ai.before_embed = None
    platform.ai.embedded.clear()
    await platform.call("POST", f"{repo}/sync")
    await platform.work()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "ready"
    # Only the sections that had no vector were sent to the provider again.
    assert len(platform.ai.embedded) == data["chunk_count"] - 2
    assert await embedded_chunks(repo_id) == data["chunk_count"]


async def test_stopping_before_the_commit_keeps_the_previous_index(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = await platform.add_repository()
    before = await platform.call("GET", f"{repo}/files")
    platform.github.commit("octo/calc", {"calc/extra.py": "def extra():\n    return 1\n"})
    await platform.call("POST", f"{repo}/sync")
    analyse = indexer.RepositoryIndexer._analyse

    def stop_while_parsing(self, sources):  # type: ignore[no-untyped-def]
        result = analyse(self, sources)
        asyncio.run_coroutine_threadsafe(_request_stop(repo), loop).result()
        return result

    loop = asyncio.get_running_loop()
    monkeypatch.setattr(indexer.RepositoryIndexer, "_analyse", stop_while_parsing)
    await platform.work()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "cancelled"
    assert await platform.call("GET", f"{repo}/files") == before
    assert await platform.call("GET", f"{repo}/symbols", params={"q": "extra"}) == []


async def _request_stop(repo: str) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(Repository)
            .where(Repository.id == repo.rsplit("/", 1)[1])
            .values(index_status="cancelling")
        )
        await db.commit()


async def test_rate_limits_are_waited_for(platform: Platform) -> None:
    platform.ai.embedding_failures = [
        AIRateLimitError("slow down", provider="mock", retry_after_seconds=0.01) for _ in range(3)
    ]
    repo = await platform.add_repository()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "ready"
    assert data["index_warning"] is None
    assert data["index_progress"]["chunks_embedded"] == data["chunk_count"]


async def test_a_persistent_rate_limit_ends_with_a_warning(
    platform: Platform, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(indexer, "RATE_LIMIT_WAITS", 1)
    platform.ai.embedding_error = AIRateLimitError(
        "quota", provider="mock", retry_after_seconds=0.01
    )
    repo = await platform.add_repository()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "ready"
    assert "rate limited" in data["index_warning"]


async def test_a_failed_attempt_is_shown_as_waiting_for_its_retry(platform: Platform) -> None:
    repo_id, repo = await connect(platform)
    (platform.github.root / "octo" / "calc.git").rename(platform.github.root / "gone.git")
    assert await platform.worker.run_once()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "queued"
    assert "git fetch failed" in data["index_progress"]["last_error"]
    assert data["index_progress"]["retry_at"]
    assert await jobs(repo_id) == ["queued"]


async def test_repeated_requests_share_one_job_and_force_wins(platform: Platform) -> None:
    repo_id, repo = await connect(platform)
    await platform.call("POST", f"{repo}/sync")
    await platform.call("POST", f"{repo}/sync", params={"force": "true"})
    async with AsyncSessionLocal() as db:
        queued = (await db.execute(select(Job).where(Job.status == "queued"))).scalars().all()
    assert len(queued) == 1 and queued[0].payload["force"] is True
    assert await platform.work() == 1
    assert await jobs(repo_id) == ["succeeded"]


async def test_a_stopped_repository_is_not_restarted_by_a_stale_job(platform: Platform) -> None:
    """A job claimed after a stop request must not bring the index back to life."""
    repo_id, repo = await connect(platform)
    await _request_stop(repo)
    await platform.work()
    data = await platform.call("GET", repo)
    assert data["index_status"] == "cancelled"
    assert await jobs(repo_id) == ["cancelled"]


async def test_workers_announce_themselves(platform: Platform) -> None:
    health = (await platform.client.get("/worker/health")).json()
    assert health["workers"] == 0 and health["status"] == "no_workers"

    worker = Worker(platform.settings, AsyncSessionLocal, platform.worker.gateway)
    running = asyncio.create_task(worker.run())
    for _ in range(50):
        health = (await platform.client.get("/worker/health")).json()
        if health["workers"]:
            break
        await asyncio.sleep(0.1)
    assert health["workers"] == 1 and health["status"] == "ok"
    worker.stop()
    await asyncio.wait_for(running, 10)
    assert (await platform.client.get("/worker/health")).json()["workers"] == 0
