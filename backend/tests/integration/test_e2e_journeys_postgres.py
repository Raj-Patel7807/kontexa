"""User journeys through the real HTTP API against a migrated PostgreSQL + pgvector database.

Skipped unless KONTEXA_TEST_DATABASE_URL points at a disposable, migrated database. Every run
uses fresh random emails, so it can share a database with other tests. The AI provider is the
mock adapter; nothing leaves the machine.
"""

import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from kontexa.core.config import Settings
from kontexa.database.session import get_db
from kontexa.main import create_app

DB_URL = os.environ.get("KONTEXA_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="KONTEXA_TEST_DATABASE_URL not set")

PASSWORD = "Journey-Passw0rd!"


@dataclass
class Account:
    client: AsyncClient
    csrf: str
    user_id: str
    email: str

    def headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf}


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(str(DB_URL))
    yield engine
    await engine.dispose()


@pytest.fixture
def app(engine: AsyncEngine) -> FastAPI:
    app = create_app(Settings(app_env="test", ai_default_provider="mock"))
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def db() -> AsyncIterator[AsyncSession]:
        # Same commit/rollback contract as kontexa.database.session.get_db.
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = db
    return app


@pytest.fixture
async def clients() -> AsyncIterator[list[AsyncClient]]:
    opened: list[AsyncClient] = []
    yield opened
    for client in opened:
        await client.aclose()


async def _signup(app: FastAPI, clients: list[AsyncClient], label: str) -> Account:
    email = f"{label}-{uuid.uuid4().hex[:10]}@example.com"
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
    clients.append(client)
    registered = await client.post(
        "/api/v1/auth/register", json={"email": email, "password": PASSWORD, "name": label}
    )
    assert registered.status_code == 201, registered.text
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    me = await client.get("/api/v1/auth/me")
    return Account(client, login.json()["csrf_token"], me.json()["id"], email)


async def _workspace(owner: Account, name: str) -> tuple[str, str]:
    ws = await owner.client.post(
        "/api/v1/workspaces",
        json={"name": f"{name} {uuid.uuid4().hex[:6]}"},
        headers=owner.headers(),
    )
    assert ws.status_code == 201, ws.text
    ws_id = ws.json()["id"]
    project = await owner.client.post(
        f"/api/v1/workspaces/{ws_id}/projects", json={"name": "Main"}, headers=owner.headers()
    )
    assert project.status_code == 201, project.text
    return ws_id, project.json()["id"]


async def test_session_lifecycle_login_logout_and_expiry(
    app: FastAPI, clients: list[AsyncClient], engine: AsyncEngine
) -> None:
    alice = await _signup(app, clients, "alice")
    assert (await alice.client.get("/api/v1/auth/me")).status_code == 200

    # Logout needs CSRF, then the session is revoked server-side.
    assert (await alice.client.post("/api/v1/auth/logout")).status_code == 403
    out = await alice.client.post("/api/v1/auth/logout", headers=alice.headers())
    assert out.status_code == 200
    assert (await alice.client.get("/api/v1/auth/me")).status_code == 401

    # A new session that expires is rejected even though the cookie is still sent.
    login = await alice.client.post(
        "/api/v1/auth/login", json={"email": alice.email, "password": PASSWORD}
    )
    assert login.status_code == 200
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE user_sessions SET expires_at = now() - interval '1 minute' "
                "WHERE user_id = :uid AND revoked_at IS NULL"
            ),
            {"uid": alice.user_id},
        )
    assert (await alice.client.get("/api/v1/auth/me")).status_code == 401

    wrong = await alice.client.post(
        "/api/v1/auth/login", json={"email": alice.email, "password": "wrong-password"}
    )
    assert wrong.status_code == 401


async def test_membership_roles_and_switching(app: FastAPI, clients: list[AsyncClient]) -> None:
    owner, guest = await _signup(app, clients, "owner"), await _signup(app, clients, "guest")
    ws_id, project_id = await _workspace(owner, "Team space")
    own_ws, _ = await _workspace(guest, "Guest space")
    base = f"/api/v1/workspaces/{ws_id}"

    # Not a member yet: no access.
    assert (await guest.client.get(base)).status_code in {403, 404}

    added = await owner.client.post(
        f"{base}/members", json={"email": guest.email, "role": "viewer"}, headers=owner.headers()
    )
    assert added.status_code == 201, added.text

    # The guest now sees both workspaces and can switch between them.
    listed = {
        w["id"]: w["current_user_role"]
        for w in (await guest.client.get("/api/v1/workspaces")).json()
    }
    assert listed == {ws_id: "viewer", own_ws: "owner"}

    # Viewers read but cannot write.
    assert (await guest.client.get(f"{base}/conversations")).status_code == 200
    create_project = await guest.client.post(
        f"{base}/projects", json={"name": "Nope"}, headers=guest.headers()
    )
    assert create_project.status_code == 403
    upload = await guest.client.post(
        f"{base}/projects/{project_id}/documents",
        json={"title": "x", "content": "y"},
        headers=guest.headers(),
    )
    assert upload.status_code == 403
    # A viewer cannot promote themselves.
    promote = await guest.client.patch(
        f"{base}/members/{guest.user_id}", json={"role": "owner"}, headers=guest.headers()
    )
    assert promote.status_code == 403

    removed = await owner.client.delete(f"{base}/members/{guest.user_id}", headers=owner.headers())
    assert removed.status_code in {200, 204}
    assert (await guest.client.get(f"{base}/conversations")).status_code in {403, 404}


async def test_chat_streams_persists_and_replays_retries(
    app: FastAPI, clients: list[AsyncClient]
) -> None:
    alice = await _signup(app, clients, "chat")
    ws_id, _ = await _workspace(alice, "Chat space")
    base = f"/api/v1/workspaces/{ws_id}/conversations"
    conv = await alice.client.post(base, json={}, headers=alice.headers())
    assert conv.status_code == 201, conv.text
    conv_id = conv.json()["id"]

    body = {"content": "Hello there", "idempotency_key": "send-1"}
    first = await alice.client.post(
        f"{base}/{conv_id}/messages/stream", json=body, headers=alice.headers()
    )
    assert first.status_code == 200
    assert first.headers["content-type"].startswith("text/event-stream")
    assert "event: token" in first.text and "event: done" in first.text

    messages = (await alice.client.get(f"{base}/{conv_id}/messages")).json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "Hello there"
    assert messages[1]["content"]

    # Retrying with the same idempotency key replays instead of duplicating.
    retry = await alice.client.post(
        f"{base}/{conv_id}/messages/stream", json=body, headers=alice.headers()
    )
    assert retry.status_code == 200 and "event: done" in retry.text
    assert len((await alice.client.get(f"{base}/{conv_id}/messages")).json()) == 2

    # Without CSRF the stream is refused and nothing is stored.
    refused = await alice.client.post(
        f"{base}/{conv_id}/messages/stream", json={"content": "no csrf"}
    )
    assert refused.status_code == 403
    assert len((await alice.client.get(f"{base}/{conv_id}/messages")).json()) == 2


async def test_documents_ingest_embed_retrieve_and_reject(
    app: FastAPI, clients: list[AsyncClient], engine: AsyncEngine
) -> None:
    alice = await _signup(app, clients, "docs")
    ws_id, project_id = await _workspace(alice, "Docs space")
    other = await alice.client.post(
        f"/api/v1/workspaces/{ws_id}/projects", json={"name": "Other"}, headers=alice.headers()
    )
    other_id = other.json()["id"]
    docs = f"/api/v1/workspaces/{ws_id}/projects/{project_id}/documents"

    marker = f"zephyrine{uuid.uuid4().hex[:6]}"
    created = await alice.client.post(
        docs,
        json={"title": "Runbook", "content": f"# Runbook\n\nRestart the {marker} service."},
        headers=alice.headers(),
    )
    assert created.status_code == 201, created.text
    job = created.json()
    assert job["status"] == "completed" and job["chunks_indexed"] >= 1
    doc_id = job["document_id"]

    # The same text in another project must never be cited for this project.
    await alice.client.post(
        f"/api/v1/workspaces/{ws_id}/projects/{other_id}/documents",
        json={"title": "Elsewhere", "content": f"The {marker} lives elsewhere."},
        headers=alice.headers(),
    )

    async with engine.connect() as conn:
        embedded = await conn.scalar(
            text(
                "SELECT count(*) FROM document_chunks c "
                "JOIN document_versions v ON v.id = c.document_version_id "
                "WHERE v.document_id = :doc AND c.embedding IS NOT NULL"
            ),
            {"doc": doc_id},
        )
    assert embedded and embedded >= 1

    retrieved = await alice.client.post(
        f"/api/v1/workspaces/{ws_id}/projects/{project_id}/rag/retrieve",
        json={"query": marker, "min_score": 0.0, "top_k": 5},
        headers=alice.headers(),
    )
    assert retrieved.status_code == 200, retrieved.text
    citations = retrieved.json()["citations"]
    assert citations, retrieved.json()
    assert {c["document_id"] for c in citations} == {doc_id}
    assert marker in citations[0]["snippet"]
    assert citations[0]["document_title"] == "Runbook"

    # Unsupported files are rejected before anything is stored.
    before = len((await alice.client.get(docs)).json())
    bad = await alice.client.post(
        f"{docs}/upload",
        files={"file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=alice.headers(),
    )
    assert bad.status_code in {400, 415, 422}, bad.text
    assert len((await alice.client.get(docs)).json()) == before


async def test_cross_tenant_access_is_denied(app: FastAPI, clients: list[AsyncClient]) -> None:
    alice, mallory = await _signup(app, clients, "victim"), await _signup(app, clients, "attacker")
    ws_a, prj_a = await _workspace(alice, "Victim space")
    ws_m, prj_m = await _workspace(mallory, "Attacker space")

    conv = await alice.client.post(
        f"/api/v1/workspaces/{ws_a}/conversations", json={}, headers=alice.headers()
    )
    conv_id = conv.json()["id"]
    doc = await alice.client.post(
        f"/api/v1/workspaces/{ws_a}/projects/{prj_a}/documents",
        json={"title": "Secret", "content": "Quarterly numbers."},
        headers=alice.headers(),
    )
    doc_id = doc.json()["document_id"]

    a = f"/api/v1/workspaces/{ws_a}"
    reads = [
        a,
        f"{a}/members",
        f"{a}/projects",
        f"{a}/projects/{prj_a}",
        f"{a}/conversations",
        f"{a}/conversations/{conv_id}",
        f"{a}/conversations/{conv_id}/messages",
        f"{a}/projects/{prj_a}/documents",
        f"{a}/projects/{prj_a}/documents/{doc_id}",
        f"{a}/projects/{prj_a}/documents/{doc_id}/chunks",
        f"{a}/projects/{prj_a}/repositories",
        f"{a}/connectors",
        f"{a}/privacy/export",
    ]
    for path in reads:
        response = await mallory.client.get(path)
        assert response.status_code in {403, 404}, (path, response.status_code)

    writes = [
        ("post", f"{a}/conversations/{conv_id}/messages/stream", {"content": "hi"}),
        ("patch", f"{a}/conversations/{conv_id}", {"title": "owned"}),
        ("delete", f"{a}/projects/{prj_a}/documents/{doc_id}", None),
        ("post", f"{a}/projects/{prj_a}/rag/retrieve", {"query": "numbers"}),
        ("post", f"{a}/members", {"email": mallory.email, "role": "owner"}),
        ("delete", a, None),
    ]
    for method, path, payload in writes:
        kwargs = {"headers": mallory.headers()}
        if payload is not None:
            kwargs["json"] = payload  # type: ignore[assignment]
        response = await getattr(mallory.client, method)(path, **kwargs)
        assert response.status_code in {403, 404}, (method, path, response.status_code)

    # Mixing the attacker's own workspace with the victim's resource ids also fails.
    m = f"/api/v1/workspaces/{ws_m}"
    for path in [
        f"{m}/conversations/{conv_id}",
        f"{m}/conversations/{conv_id}/messages",
        f"{m}/projects/{prj_m}/documents/{doc_id}",
    ]:
        response = await mallory.client.get(path)
        assert response.status_code in {403, 404}, (path, response.status_code)

    # The victim's project id under the attacker's workspace yields nothing.
    foreign = await mallory.client.get(f"{m}/projects/{prj_a}/documents")
    assert foreign.status_code == 404 or foreign.json() == [], foreign.text

    # The victim's data is untouched.
    assert (await alice.client.get(f"{a}/conversations/{conv_id}")).status_code == 200
    assert (await alice.client.get(f"{a}/projects/{prj_a}/documents/{doc_id}")).status_code == 200
