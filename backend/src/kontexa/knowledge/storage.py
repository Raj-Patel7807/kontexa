"""File storage abstraction supporting local and pluggable cloud storage."""

import abc
import uuid
from pathlib import Path


class BaseStorageAdapter(abc.ABC):
    """Abstract interface for storing raw uploaded file blobs."""

    @abc.abstractmethod
    async def save_file(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        filename: str,
        content: bytes,
    ) -> str:
        """Store raw document bytes and return a persistent storage URI or path."""

    @abc.abstractmethod
    async def read_file(self, storage_path: str) -> bytes:
        """Retrieve raw document bytes by storage path."""

    @abc.abstractmethod
    async def delete_file(self, storage_path: str) -> bool:
        """Delete document bytes from storage."""


class LocalStorageAdapter(BaseStorageAdapter):
    """Local filesystem storage adapter for local developer environment and testing.

    Files are stored under a configurable root directory segregated by workspace and project.
    """

    def __init__(self, base_dir: str | Path = "./data/uploads") -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    async def save_file(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        filename: str,
        content: bytes,
    ) -> str:
        """Persist file into local uploads directory structured by tenant."""
        target_dir = self.base_dir / str(workspace_id) / str(project_id)
        target_dir.mkdir(parents=True, exist_ok=True)

        unique_prefix = uuid.uuid4().hex[:12]
        safe_filename = f"{unique_prefix}_{Path(filename).name}"
        file_path = target_dir / safe_filename

        file_path.write_bytes(content)
        return str(file_path)

    async def read_file(self, storage_path: str) -> bytes:
        """Read file from local filesystem."""
        path = Path(storage_path)
        if not path.exists():
            raise FileNotFoundError(f"Storage path '{storage_path}' not found.")
        return path.read_bytes()

    async def delete_file(self, storage_path: str) -> bool:
        """Delete file from local filesystem."""
        path = Path(storage_path)
        if path.exists():
            path.unlink()
            return True
        return False
