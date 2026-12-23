"""Stand-ins for GitHub and the AI provider, used with the real application and database."""

import hashlib
import json
import math
import re
import subprocess
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response

from kontexa.ai.interfaces import (
    BaseAIProvider,
    EmbeddingRequest,
    EmbeddingResponse,
    LLMRequest,
    LLMResponse,
    LLMStreamChunk,
    ProviderHealthStatus,
    TokenUsage,
)
from kontexa.codeintel.chunker import identifier_tokens

USAGE = TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15, cost_usd=0.001)

SAMPLE_FILES = {
    "README.md": "# Calculator\n\nA small invoicing calculator.\n",
    "calc/__init__.py": "",
    "calc/ops.py": (
        '"""Arithmetic helpers."""\n\n\n'
        "def divide(total, parts):\n"
        '    """Split a total into equal parts."""\n'
        "    return total / parts\n\n\n"
        "def multiply(a, b):\n"
        "    return a * b\n"
    ),
    "calc/invoice.py": (
        '"""Invoices."""\n\n'
        "from calc.ops import divide, multiply\n\n\n"
        "class Invoice:\n"
        '    """An invoice with a fixed price."""\n\n'
        "    def __init__(self, price, quantity):\n"
        "        self.price = price\n"
        "        self.quantity = quantity\n\n"
        "    def total(self):\n"
        "        return multiply(self.price, self.quantity)\n\n"
        "    def installments(self, months):\n"
        "        return divide(self.total(), months)\n"
    ),
    "tests/test_ops.py": (
        "from calc.ops import divide\n\n\ndef test_divide():\n    assert divide(6, 3) == 2\n"
    ),
    "web/app.ts": (
        'import { format } from "./format";\n\n'
        "export function render(total: number): string {\n  return format(total);\n}\n"
    ),
    "web/format.ts": "export const format = (value: number) => value.toFixed(2);\n",
    "config/settings.py": 'GITHUB_TOKEN = "ghp_' + "a1B2" * 10 + '"\n',
    "node_modules/pkg/index.js": "module.exports = 1;\n",
}


def git(cwd: Path, *args: str) -> str:
    """Run git for test setup."""
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com"]
    result = subprocess.run(
        ["git", *identity, *args], cwd=cwd, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


class FakeGitHub:
    """A GitHub API server plus bare git repositories on disk."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.pulls: list[dict[str, Any]] = []
        self.diffs: dict[int, str] = {}
        self.reviews: list[dict[str, Any]] = []
        self.issues: dict[int, dict[str, Any]] = {}
        self.calls: list[tuple[str, str, str | None]] = []
        self.user = {"login": "octo", "name": "Octo Cat", "avatar_url": "https://example.com/a.png"}
        self.emails = [{"email": "octo@example.com", "verified": True, "primary": True}]
        self._server = uvicorn.Server(
            uvicorn.Config(self._app(), host="127.0.0.1", port=0, log_level="error")
        )
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def start(self) -> str:
        """Start the server and return its URL."""
        self._thread.start()
        while not self._server.started:
            time.sleep(0.01)
        port = self._server.servers[0].sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}"

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=5)

    def create_repository(self, full_name: str, files: dict[str, str]) -> str:
        """Create a repository with one commit on main. Returns the commit."""
        bare = self.root / f"{full_name}.git"
        bare.mkdir(parents=True)
        git(bare, "init", "--bare", "--quiet", "--initial-branch=main")
        git(bare, "config", "uploadpack.allowAnySHA1InWant", "true")
        return self.commit(full_name, files)

    def commit(self, full_name: str, files: dict[str, str | None], branch: str = "main") -> str:
        """Commit file changes; None deletes a file."""
        work = self.root / "work" / full_name
        if not work.exists():
            work.mkdir(parents=True)
            git(work, "init", "--quiet", f"--initial-branch={branch}")
            git(work, "remote", "add", "origin", str(self.root / f"{full_name}.git"))
        for path, content in files.items():
            target = work / path
            if content is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content.encode())
        git(work, "add", "--all", "--force")
        git(work, "commit", "--quiet", "--message=change")
        git(work, "push", "--quiet", "origin", f"HEAD:{branch}")
        return git(work, "rev-parse", "HEAD")

    def show(self, full_name: str, ref: str) -> str:
        return git(self.root / f"{full_name}.git", "show", ref)

    def branches(self, full_name: str) -> list[str]:
        output = git(self.root / f"{full_name}.git", "branch", "--format=%(refname:short)")
        return output.split("\n")

    def _app(self) -> FastAPI:
        app = FastAPI()

        @app.middleware("http")
        async def record(request: Request, call_next: Callable) -> Response:
            self.calls.append(
                (request.method, request.url.path, request.headers.get("authorization"))
            )
            return await call_next(request)

        @app.post("/login/oauth/access_token")
        async def token(request: Request) -> dict:
            return {"access_token": "gho_" + "t" * 36, "scope": "repo,read:user"}

        @app.get("/user")
        async def user() -> dict:
            return self.user

        @app.get("/user/emails")
        async def emails() -> list:
            return self.emails

        @app.delete("/applications/{client}/token", status_code=204)
        async def revoke(client: str) -> None:
            return None

        @app.get("/user/repos")
        async def repos() -> list:
            return [await repository("octo", "calc")]

        @app.get("/repos/{owner}/{name}")
        async def repository(owner: str, name: str) -> dict:
            if not (self.root / owner / f"{name}.git").exists():
                raise HTTPException(404)
            return {
                "full_name": f"{owner}/{name}",
                "description": "A calculator",
                "private": False,
                "default_branch": "main",
                "language": "Python",
                "pushed_at": "2026-01-01T00:00:00Z",
            }

        @app.get("/repos/{owner}/{name}/branches")
        async def branches(owner: str, name: str) -> list:
            return [{"name": b} for b in self.branches(f"{owner}/{name}")]

        @app.get("/repos/{owner}/{name}/pulls")
        async def pulls(owner: str, name: str, head: str = "") -> list:
            return [p for p in self.pulls if not head or head == f"{owner}:{p['head']['ref']}"]

        @app.get("/repos/{owner}/{name}/pulls/{number}")
        async def pull(owner: str, name: str, number: int, request: Request) -> Response:
            if "diff" in request.headers["accept"]:
                return Response(self.diffs[number])
            found = next(p for p in self.pulls if p["number"] == number)
            return Response(json.dumps(found), media_type="application/json")

        @app.post("/repos/{owner}/{name}/pulls", status_code=201)
        async def create_pull(owner: str, name: str, request: Request) -> dict:
            body = await request.json()
            return self.add_pull(body["title"], body["head"], body=body["body"], draft=True)

        @app.post("/repos/{owner}/{name}/pulls/{number}/reviews")
        async def review(owner: str, name: str, number: int, request: Request) -> dict:
            self.reviews.append(await request.json())
            return {"html_url": f"https://github.com/{owner}/{name}/pull/{number}#review"}

        @app.get("/repos/{owner}/{name}/issues/{number}")
        async def issue(owner: str, name: str, number: int) -> dict:
            return self.issues[number]

        @app.get("/repos/{owner}/{name}/contents/{path:path}")
        async def contents(owner: str, name: str, path: str, ref: str) -> Response:
            return Response(self.show(f"{owner}/{name}", f"{ref}:{path}"))

        return app

    def add_pull(self, title: str, head: str, *, body: str = "", draft: bool = False) -> dict:
        number = len(self.pulls) + 1
        pull = {
            "number": number,
            "title": title,
            "body": body,
            "draft": draft,
            "head": {"ref": head, "sha": "c" * 40},
            "user": {"login": "octo"},
            "html_url": f"https://github.com/octo/calc/pull/{number}",
            "updated_at": "2026-01-01T00:00:00Z",
        }
        self.pulls.append(pull)
        return pull


class ScriptedProvider(BaseAIProvider):
    """Answers structured requests from a script and embeds text by its words.

    `script` maps a schema name to a list of answers; the last one repeats.
    """

    def __init__(self) -> None:
        self.script: dict[str, list[dict]] = {}
        self.prompts: list[tuple[str, str]] = []
        self.answer = "The total is split by [calc/ops.py:4-6]. See [missing.py:1-2]."
        self.embedded: list[str] = []
        self.embedding_error: Exception | None = None
        # Errors raised by the next embedding calls, one per call, before any succeeds.
        self.embedding_failures: list[Exception] = []
        # Awaited before each embedding call, to act while a run is in progress.
        self.before_embed: Callable[[], Awaitable[None]] | None = None
        self.error: Exception | None = None

    @property
    def provider_name(self) -> str:
        return "mock"

    def prompt(self, schema: str) -> str:
        """The most recent prompt that asked for a schema."""
        return next(text for name, text in reversed(self.prompts) if name == schema)

    async def complete(self, request: LLMRequest) -> LLMResponse:
        if self.error:
            raise self.error
        match = re.search(r'"title":"(\w+)","type":"object"\}$', request.system_prompt or "")
        name = match.group(1) if match else "text"
        self.prompts.append((name, "\n".join(m.content for m in request.messages)))
        answers = self.script.get(name, [])
        if not answers and name == "AgentAction":
            answers = [{"reason": "Enough information", "tool": "finish"}]
        assert answers, f"no scripted answer for {name}"
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        return LLMResponse(
            content=json.dumps(answer), model=request.model or "m", provider="mock", usage=USAGE
        )

    async def stream_chat(self, request: LLMRequest) -> AsyncIterator[LLMStreamChunk]:
        if self.error:
            raise self.error
        self.prompts.append(("text", request.messages[-1].content))
        for part in re.findall(r"\S+\s*", self.answer):
            yield LLMStreamChunk(delta=part, model="m")
        yield LLMStreamChunk(delta="", model="m", finish_reason="stop", usage=USAGE)

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        if self.before_embed:
            await self.before_embed()
        if self.embedding_error:
            raise self.embedding_error
        if self.embedding_failures:
            raise self.embedding_failures.pop(0)
        self.embedded.extend(request.texts)
        return EmbeddingResponse(
            embeddings=[_embed(text) for text in request.texts],
            model="mock-embedding",
            provider="mock",
            dimensions=1536,
            usage=USAGE,
        )

    async def check_health(self) -> ProviderHealthStatus:
        return ProviderHealthStatus(provider="mock", is_healthy=True, latency_ms=0, message="ok")


def _embed(text: str) -> list[float]:
    vector = [0.0] * 1536
    for token in identifier_tokens(text):
        vector[int(hashlib.sha256(token.encode()).hexdigest(), 16) % 1536] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]
