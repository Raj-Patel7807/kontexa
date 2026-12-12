"""Isolated temp workspace for agent-generated files.

Safety invariants:
1. Nothing in the workspace is executed: generated code is only parsed (syntax checks).
2. Every path is confined to the temp root (no traversal, no absolute paths).
3. Secret-looking files (.env, id_rsa, *.pem, ...) cannot be written or read.
4. File sizes are capped, and the directory is deleted when the context exits.
"""

import ast
import json
import logging
import shutil
import tempfile
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from kontexa.core.exceptions import PermissionDeniedError, ValidationError
from kontexa.schemas.tasks import SandboxExecutionLimits, TestRunOutcome

logger = logging.getLogger(__name__)


class IsolatedWorkspaceSandbox:
    """Manages an isolated directory environment for generating patches and running tests."""

    def __init__(
        self,
        task_id: uuid.UUID,
        limits: SandboxExecutionLimits | None = None,
    ) -> None:
        self.task_id = task_id
        self.limits = limits or SandboxExecutionLimits()
        self._workspace_root: Path | None = None

    @asynccontextmanager
    async def create_isolated_environment(self) -> AsyncIterator[Path]:
        """Context manager spinning up an ephemeral isolated workspace directory."""
        prefix = f"kontexa_sandbox_{str(self.task_id)[:8]}_"
        temp_dir = tempfile.mkdtemp(prefix=prefix)
        self._workspace_root = Path(temp_dir).resolve()

        try:
            # Seed default project layout
            (self._workspace_root / "src").mkdir(parents=True, exist_ok=True)
            (self._workspace_root / "tests").mkdir(parents=True, exist_ok=True)
            yield self._workspace_root
        finally:
            # Secure cleanup: remove all ephemeral workspace artifacts
            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception as exc:
                logger.warning("Failed to clean up sandbox dir %s: %s", temp_dir, exc)

    def validate_path_safety(self, relative_path: str) -> Path:
        """Enforce path traversal guards and blocked file pattern checks."""
        if not self._workspace_root:
            raise ValidationError("Sandbox workspace root is not initialized.")

        # Guard against path traversal (../ or absolute paths)
        target = (self._workspace_root / relative_path).resolve()
        if target == self._workspace_root or not target.is_relative_to(self._workspace_root):
            raise PermissionDeniedError(
                f"Path traversal detected! Path '{relative_path}' escapes sandbox root."
            )

        # Check blocked filename patterns
        file_name = target.name.lower()
        for pat in self.limits.blocked_patterns:
            if pat.startswith("*") and file_name.endswith(pat[1:]):
                raise PermissionDeniedError(f"Access to restricted pattern '{pat}' is prohibited.")
            if pat in file_name:
                raise PermissionDeniedError(f"Access to restricted pattern '{pat}' is prohibited.")

        return target

    def write_file(self, relative_path: str, content: str) -> None:
        """Write content to an isolated sandbox file with size limits."""
        target_path = self.validate_path_safety(relative_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        content_bytes = content.encode("utf-8")
        max_bytes = self.limits.max_disk_mb * 1024 * 1024
        if len(content_bytes) > max_bytes:
            msg = f"File content exceeds disk ceiling ({max_bytes} bytes)."
            raise ValidationError(msg)

        target_path.write_text(content, encoding="utf-8")

    def read_file(self, relative_path: str) -> str:
        """Read content from an isolated sandbox file."""
        target_path = self.validate_path_safety(relative_path)
        if not target_path.exists():
            raise ValidationError(f"File '{relative_path}' not found in sandbox.")
        return target_path.read_text(encoding="utf-8")

    def check_syntax(self, relative_path: str, attempt: int = 1) -> TestRunOutcome:
        """Parse a generated file without executing it. Unsupported types pass unchecked."""
        start = time.perf_counter()
        content = self.read_file(relative_path)
        suffix = Path(relative_path).suffix.lower()
        error = ""
        if suffix == ".py":
            kind = "python-syntax"
            try:
                ast.parse(content, filename=relative_path)
            except SyntaxError as exc:
                error = f"line {exc.lineno}: {exc.msg}"
        elif suffix == ".json":
            kind = "json-syntax"
            try:
                json.loads(content)
            except json.JSONDecodeError as exc:
                error = f"line {exc.lineno}: {exc.msg}"
        else:
            kind = "not-checked"
        return TestRunOutcome(
            attempt_number=attempt,
            command=f"{kind} {relative_path}",
            exit_code=1 if error else 0,
            passed=not error,
            stdout="" if error else ("ok" if kind != "not-checked" else "no checker for type"),
            stderr=error,
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
