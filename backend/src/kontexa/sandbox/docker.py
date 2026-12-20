"""Run repository commands in throwaway containers.

Repository code is untrusted. It only ever runs in a container without capabilities, with a
read-only root filesystem, resource limits and, while tests run, no network. The source tree is
copied into a volume, so nothing on the worker host is mounted and remote daemons work as well.
"""

import asyncio
import io
import logging
import subprocess
import tarfile
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from kontexa.core.config import Settings
from kontexa.core.logging import redact_secrets
from kontexa.core.secrets import redact_credentials
from kontexa.sandbox.commands import CommandPlan

logger = logging.getLogger(__name__)

MAX_OUTPUT_CHARS = 20_000
_USER = "1000:1000"


@dataclass
class CommandResult:
    """Outcome of one phase. `status` is passed, failed, timeout, error or not_run."""

    phase: str
    command: str
    status: str
    exit_code: int | None = None
    duration_ms: int = 0
    output: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def not_run(reason: str) -> CommandResult:
    """A test run that did not happen, with the reason users see."""
    return CommandResult("test", "", "not_run", output=reason)


class DockerSandbox:
    """Executes a command plan against a copy of a source tree."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def run_tests(self, root: Path, plan: CommandPlan | None) -> list[CommandResult]:
        """Install dependencies with network access, then run the tests without it."""
        if self.settings.sandbox_mode != "docker":
            return [not_run("Test execution is disabled on this server (SANDBOX_MODE=disabled).")]
        if plan is None:
            return [not_run("No test command was detected. Set one in the repository settings.")]
        image = self.settings.sandbox_images[plan.toolchain]
        volume = f"kontexa-{uuid.uuid4().hex}"
        created = await self._docker("volume", "create", volume, timeout=30)
        if created.returncode != 0:
            logger.error("Docker is unavailable: %s", _decode(created))
            return [
                CommandResult(
                    "test",
                    plan.test,
                    "error",
                    output="Docker is not available to the worker, so the tests could not run.",
                )
            ]
        results: list[CommandResult] = []
        try:
            copied = await self._copy_source(root, volume, image)
            if copied.status != "passed":
                return [copied]
            if plan.install:
                install = await self._phase("install", plan.install, volume, image, network=True)
                results.append(install)
                if install.status != "passed":
                    return results
            results.append(await self._phase("test", plan.test, volume, image, network=False))
            return results
        finally:
            await self._docker("volume", "rm", "--force", volume, timeout=60)

    async def _copy_source(self, root: Path, volume: str, image: str) -> CommandResult:
        archive = await asyncio.to_thread(_archive, root)
        # Root is needed once, without network, to hand the volume to the unprivileged user.
        result = await self._container(
            ["tar -xf - -C /workspace && chown -R 1000:1000 /workspace"],
            volume,
            image,
            extra=["--interactive", "--network=none", "--cap-add=CHOWN", "--cap-add=DAC_OVERRIDE"],
            user="0:0",
            stdin=archive,
        )
        return self._result("prepare", "copy source", result, 0)

    async def _phase(
        self, phase: str, command: str, volume: str, image: str, *, network: bool
    ) -> CommandResult:
        started = time.perf_counter()
        result = await self._container(
            [command],
            volume,
            image,
            extra=["--network=bridge" if network else "--network=none"],
            user=_USER,
        )
        return self._result(phase, command, result, int((time.perf_counter() - started) * 1000))

    def _result(
        self,
        phase: str,
        command: str,
        result: "subprocess.CompletedProcess[bytes] | None",
        duration: int,
    ) -> CommandResult:
        if result is None:
            limit = self.settings.sandbox_timeout_seconds
            return CommandResult(
                phase, command, "timeout", None, duration, f"Stopped after {limit} seconds."
            )
        # 125 is reserved by Docker for its own failures, such as a missing image.
        outcomes = {0: "passed", 125: "error"}
        return CommandResult(
            phase,
            command,
            outcomes.get(result.returncode, "failed"),
            result.returncode,
            duration,
            _decode(result),
        )

    async def _container(
        self,
        command: list[str],
        volume: str,
        image: str,
        *,
        extra: list[str],
        user: str,
        stdin: bytes | None = None,
    ) -> "subprocess.CompletedProcess[bytes] | None":
        """Run a shell command in a new container; None if it exceeded the time limit."""
        name = f"kontexa-{uuid.uuid4().hex}"
        runtime = self.settings.sandbox_runtime
        args = [
            "run",
            "--rm",
            f"--name={name}",
            f"--user={user}",
            "--read-only",
            "--tmpfs=/tmp:rw,exec,size=512m,mode=1777",
            f"--volume={volume}:/workspace",
            "--workdir=/workspace",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=512",
            f"--memory={self.settings.sandbox_memory}",
            f"--memory-swap={self.settings.sandbox_memory}",
            f"--cpus={self.settings.sandbox_cpus}",
            "--env=HOME=/workspace/.kontexa-home",
            "--env=CI=true",
            "--env=PIP_DISABLE_PIP_VERSION_CHECK=1",
            *([f"--runtime={runtime}"] if runtime else []),
            *extra,
            image,
            "sh",
            "-c",
            *command,
        ]
        try:
            return await self._docker(
                *args, timeout=self.settings.sandbox_timeout_seconds, stdin=stdin
            )
        except subprocess.TimeoutExpired:
            await self._docker("rm", "--force", name, timeout=60)
            return None

    async def _docker(
        self, *args: str, timeout: float, stdin: bytes | None = None
    ) -> "subprocess.CompletedProcess[bytes]":
        def call() -> "subprocess.CompletedProcess[bytes]":
            try:
                return subprocess.run(
                    ["docker", *args],
                    input=stdin,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=timeout,
                    check=False,
                )
            except FileNotFoundError:
                return subprocess.CompletedProcess(args, 125, b"docker: command not found")

        return await asyncio.to_thread(call)


def _archive(root: Path) -> bytes:
    """Tar of the working tree without git data."""
    buffer = io.BytesIO()

    def keep(item: tarfile.TarInfo) -> tarfile.TarInfo | None:
        if item.name == ".git" or item.name.startswith(".git/"):
            return None
        # With the worker's own uid, tar could not set file modes without CAP_FOWNER.
        item.uid = item.gid = 0
        item.uname = item.gname = ""
        return item

    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for path in sorted(root.iterdir()):
            archive.add(path, arcname=path.name, filter=keep)
    return buffer.getvalue()


def _decode(result: "subprocess.CompletedProcess[bytes]") -> str:
    text = (result.stdout or b"").decode("utf-8", "replace").replace("\0", "")
    if len(text) > MAX_OUTPUT_CHARS:
        half = MAX_OUTPUT_CHARS // 2
        text = f"{text[:half]}\n... output shortened ...\n{text[-half:]}"
    return redact_credentials(redact_secrets(text))
