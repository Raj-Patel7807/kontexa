"""Repository tree entry, commit metadata, and content contracts."""

from dataclasses import dataclass


@dataclass
class CommitMetadata:
    """Commit snapshot details."""

    sha: str
    message: str
    author: str
    committed_at: str


@dataclass
class RepoTreeEntry:
    """Entry in a repository Git tree."""

    path: str
    mode: str
    type: str  # 'blob' or 'tree'
    sha: str  # Git blob or tree SHA
    size: int | None = None
    url: str | None = None


@dataclass
class FetchedBlobContent:
    """Retrieved blob content and provenance metadata."""

    path: str
    blob_sha: str
    commit_sha: str
    content: str
    size_bytes: int
    is_binary: bool = False
