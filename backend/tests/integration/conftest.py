"""The real application and worker on PostgreSQL, with fake GitHub and AI providers."""

import asyncio
import json
import os
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import text

from kontexa.ai.gateway import AIGateway
from kontexa.core.config import Settings
from kontexa.database.session import AsyncSessionLocal, engine
from kontexa.main import create_app
from kontexa.worker.main import Worker
from tests.integration.fakes import SAMPLE_FILES, FakeGitHub, ScriptedProvider

DATABASE = os.environ.get("KONTEXA_TEST_DATABASE_URL", "")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip this package when no test database is configured."""
    if DATABASE:
        return
    skip = pytest.mark.skip(reason="KONTEXA_TEST_DATABASE_URL is not set")
    for item in items:
        if "integration" in item.path.parts:
            item.add_marker(skip)


class MemoryRedis:
    """The few Redis commands the application uses."""

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    async def get(self, key: str) -> Any:
        return self.data.get(key)

    async def set(self, key: str, value: Any, ex: int | None = None) -> None:
        self.data[key] = value


@pytest.fixture(scope="session")
async def database() -> AsyncIterator[None]:
    """Recreate the schema of the test database with the real migrations."""
    name = DATABASE.rsplit("/", 1)[-1]
    if not name.endswith(("_test", "_ci")):
        pytest.exit("KONTEXA_TEST_DATABASE_URL must name a database ending in _test or _ci.")
    async with engine.begin() as connection:
        await connection.execute(text("DROP SCHEMA IF EXISTS legacy CASCADE"))
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "migrations"))
    await asyncio.to_thread(command.upgrade, config, "head")
    await engine.dispose()
    yield
    await engine.dispose()


@pytest.fixture
def github(tmp_path: Path) -> Iterator[FakeGitHub]:
    fake = FakeGitHub(tmp_path)
    fake.url = fake.start()  # type: ignore[attr-defined]
    fake.create_repository("octo/calc", dict(SAMPLE_FILES))
    yield fake
    fake.stop()


@dataclass
class Platform:
    """The running system and a signed-in user."""

    client: AsyncClient
    settings: Settings
    github: FakeGitHub
    ai: ScriptedProvider
    worker: Worker
    email: str = ""
    workspace: str = ""
    headers: dict[str, str] = field(default_factory=dict)

    async def call(self, method: str, path: str, status: int = 200, **kwargs: Any) -> Any:
        """Call the API inside the workspace and check the status."""
        response: Response = await self.client.request(
            method, f"/api/v1/workspaces/{self.workspace}{path}", headers=self.headers, **kwargs
        )
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    async def work(self) -> int:
        """Run queued jobs until none is due."""
        count = 0
        while await self.worker.run_once():
            count += 1
        return count

    async def sign_up(self, email: str) -> None:
        """Create a user and use the personal workspace."""
        self.client.cookies.clear()
        body = {"email": email, "password": "CorrectHorse42!", "name": "Test User"}
        created = await self.client.post("/api/v1/auth/register", json=body)
        assert created.status_code == 201, created.text
        await self.sign_in(email)

    async def sign_in(self, email: str) -> None:
        self.client.cookies.clear()
        body = {"email": email, "password": "CorrectHorse42!"}
        session = (await self.client.post("/api/v1/auth/login", json=body)).json()
        self.email = email
        self.workspace = session["active_workspace_id"]
        self.headers = {"x-csrf-token": session["csrf_token"]}

    async def connect_github(self) -> None:
        """Walk through the OAuth flow."""
        url = (await self.call("POST", "/github/authorize"))["url"]
        state = url.split("state=")[1].split("&")[0]
        await self.call("POST", "/github/callback", json={"code": "abc", "state": state})

    async def add_repository(self) -> str:
        """Connect and index the sample repository. Returns its path prefix."""
        repo = await self.call("POST", "/repositories", 201, json={"full_name": "octo/calc"})
        await self.work()
        return f"/repositories/{repo['id']}"

    async def chat(self, repo: str, message: str, **body: Any) -> list[tuple[str, dict]]:
        """Ask a question and return the parsed events."""
        response = await self.client.post(
            f"/api/v1/workspaces/{self.workspace}{repo}/chat",
            headers=self.headers,
            json={"message": message, **body},
        )
        assert response.status_code == 200, response.text
        return parse_events(response.text)


def parse_events(body: str) -> list[tuple[str, dict]]:
    """Parse an SSE body."""
    events = []
    for block in body.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.split("\n") if not line.startswith(":") and line
        )
        if "event" in fields:
            events.append((fields["event"], json.loads(fields["data"])))
    return events


@pytest.fixture
async def platform(
    database: None, github: FakeGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Platform]:
    """A clean system with one user who owns a workspace."""
    async with engine.begin() as connection:
        await connection.execute(
            text("TRUNCATE users, workspaces, webhook_deliveries RESTART IDENTITY CASCADE")
        )
    monkeypatch.setattr("kontexa.retrieval.search.redis_client", MemoryRedis())
    url: str = github.url  # type: ignore[attr-defined]
    settings = Settings(
        app_env="test",
        github_client_id="client",
        github_client_secret="secret",
        github_webhook_secret="webhook-secret",
        github_api_base=url,
        github_base_url=url,
        ai_max_retries=0,
    )
    # OAuth goes to the fake server, git to the bare repositories on disk.
    monkeypatch.setattr(
        "kontexa.repositories.git.remote_url", lambda _, name: str(tmp_path / f"{name}.git")
    )
    provider = ScriptedProvider()
    gateway = AIGateway(settings, {"mock": provider})
    app = create_app(settings)
    app.state.ai_gateway = gateway
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        system = Platform(
            client=client,
            settings=settings,
            github=github,
            ai=provider,
            worker=Worker(settings, AsyncSessionLocal, gateway),
        )
        await system.sign_up("owner@example.com")
        yield system
