"""Run git with credentials kept out of arguments, config files and logs."""

import asyncio
import base64
import os
import shutil
import stat
import subprocess
import tempfile
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from kontexa.core.config import Settings
from kontexa.core.exceptions import KontexaError
from kontexa.core.logging import redact_secrets

GIT_TIMEOUT_SECONDS = 600


class GitError(KontexaError):
    """A git command failed."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="GIT_ERROR", status_code=502)


def _environment(settings: Settings, token: str | None) -> dict[str, str]:
    """A minimal environment: no user config, no prompts, and no server secrets."""
    keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "SSL_CERT_FILE", "HTTPS_PROXY")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    env |= {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_LFS_SKIP_SMUDGE": "1",
    }
    config = {
        "core.hooksPath": os.devnull,
        # Check links out as plain files so they cannot point outside the workspace.
        "core.symlinks": "false",
        "core.autocrlf": "false",
        "core.longpaths": "true",
    }
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        config[f"http.{settings.github_base_url}/.extraheader"] = f"Authorization: Basic {basic}"
    env["GIT_CONFIG_COUNT"] = str(len(config))
    for index, (key, value) in enumerate(config.items()):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env


def remote_url(settings: Settings, full_name: str) -> str:
    """Clone URL, built from configuration and never taken from user input."""
    return f"{settings.github_base_url}/{full_name}.git"


class Git:
    """Git commands inside one working tree."""

    def __init__(self, root: Path, settings: Settings, token: str | None = None) -> None:
        self.root = root
        self._env = _environment(settings, token)

    async def run(
        self, *args: str, stdin: str | None = None, extra_env: dict[str, str] | None = None
    ) -> str:
        """Run git and return stdout. Output is UTF-8 with line endings untouched."""

        def call() -> subprocess.CompletedProcess[bytes]:
            return subprocess.run(
                ["git", *args],
                cwd=self.root,
                env=self._env | (extra_env or {}),
                input=stdin.encode("utf-8") if stdin is not None else None,
                stdin=subprocess.DEVNULL if stdin is None else None,
                capture_output=True,
                timeout=GIT_TIMEOUT_SECONDS,
                check=False,
            )

        try:
            result = await asyncio.to_thread(call)
        except subprocess.TimeoutExpired as exc:
            raise GitError(f"git {args[0]} timed out.") from exc
        if result.returncode != 0:
            detail = redact_secrets(result.stderr.decode("utf-8", "replace")).strip()
            raise GitError(f"git {args[0]} failed: {detail[-500:]}")
        return result.stdout.decode("utf-8", "replace")

    async def head(self) -> str:
        return (await self.run("rev-parse", "HEAD")).strip()


def _remove_tree(path: Path) -> None:
    def make_writable(function: Callable[[str], object], name: str, _: BaseException) -> None:
        os.chmod(name, stat.S_IWRITE)  # git marks objects read-only, which blocks Windows
        function(name)

    shutil.rmtree(path, onexc=make_writable)


@asynccontextmanager
async def checkout(
    settings: Settings,
    full_name: str,
    *,
    branch: str | None = None,
    commit: str | None = None,
    token: str | None = None,
) -> AsyncIterator[Git]:
    """Shallow-fetch one branch or commit into a temporary directory, removed afterwards."""
    root = Path(await asyncio.to_thread(tempfile.mkdtemp, prefix="kontexa-"))
    try:
        git = Git(root, settings, token)
        await git.run("init", "--quiet")
        await git.run("remote", "add", "origin", remote_url(settings, full_name))
        ref = commit or f"refs/heads/{branch}"
        await git.run("fetch", "--quiet", "--depth=1", "--no-tags", "origin", ref)
        await git.run("checkout", "--quiet", "--detach", "FETCH_HEAD")
        yield git
    finally:
        await asyncio.to_thread(_remove_tree, root)
