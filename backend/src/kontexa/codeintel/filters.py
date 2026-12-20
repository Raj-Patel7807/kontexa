"""Repository tree filtering, ignore patterns, and size rules for safe indexing."""

import fnmatch
from dataclasses import dataclass
from pathlib import PurePosixPath

# Maximum file size ceiling for indexing code/text files (500 KB)
DEFAULT_MAX_FILE_BYTES: int = 512_000

# Files and directory patterns to ignore unconditionally
DEFAULT_IGNORE_PATTERNS: list[str] = [
    # VCS
    ".git/*",
    ".git",
    ".svn/*",
    ".hg/*",
    # Dependencies
    "node_modules/*",
    "vendor/*",
    ".venv/*",
    "venv/*",
    "__pycache__/*",
    "*.pyc",
    "*.pyo",
    ".pnpm-store/*",
    # Build artifacts
    "dist/*",
    "build/*",
    "target/*",
    "out/*",
    ".next/*",
    ".turbo/*",
    "*.egg-info/*",
    # Binaries and archives
    "*.exe",
    "*.dll",
    "*.so",
    "*.dylib",
    "*.zip",
    "*.tar.gz",
    "*.tgz",
    "*.bin",
    "*.iso",
    "*.jar",
    "*.war",
    "*.7z",
    # Media and graphics
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.svg",
    "*.ico",
    "*.webp",
    "*.mp3",
    "*.mp4",
    "*.avi",
    "*.mov",
    "*.wav",
    # Data & large artifacts
    "*.sqlite",
    "*.sqlite3",
    "*.db",
    "*.parquet",
    "*.onnx",
    "*.safetensors",
    "*.pt",
    "*.bin",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "uv.lock",
    "poetry.lock",
    "Cargo.lock",
    "go.sum",
    "composer.lock",
    "Gemfile.lock",
    "*.min.js",
    "*.min.css",
    "*.map",
]

# Supported programming languages and text format extensions
INDEXABLE_EXTENSIONS: set[str] = {
    # Documentation & Text
    ".md",
    ".markdown",
    ".txt",
    ".rst",
    ".adoc",
    # Programming Languages
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".go",
    ".rs",
    ".java",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".scala",
    ".kt",
    ".swift",
    ".sh",
    ".bash",
    ".sql",
    ".mjs",
    ".cjs",
    ".mts",
    ".cts",
    ".cc",
    ".cxx",
    ".hh",
    ".kts",
    ".vue",
    ".svelte",
    ".css",
    ".scss",
    ".html",
    ".graphql",
    ".proto",
    ".tf",
    # Configurations
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".xml",
    ".ini",
    ".env.example",
    "dockerfile",
    "makefile",
}


@dataclass
class TreeEntryFilterResult:
    """Result indicating if a repository path should be fetched and indexed."""

    should_index: bool
    reason: str


def is_path_indexable(
    path: str,
    size_bytes: int | None = None,
    max_bytes: int = DEFAULT_MAX_FILE_BYTES,
    custom_ignores: list[str] | None = None,
) -> TreeEntryFilterResult:
    """Evaluate whether a repository path passes ignore, extension, and size criteria.

    Args:
        path: Relative repository file path (e.g. 'src/kontexa/main.py').
        size_bytes: File byte size if known from tree metadata.
        max_bytes: Upper ceiling on file size.
        custom_ignores: Optional project-specific ignore patterns.
    """
    normalized_path = PurePosixPath(path).as_posix()
    filename = PurePosixPath(path).name.lower()

    # 1. Check size limit if known
    if size_bytes is not None and size_bytes > max_bytes:
        size_kb = round(size_bytes / 1024, 1)
        max_kb = round(max_bytes / 1024, 1)
        return TreeEntryFilterResult(
            should_index=False,
            reason=f"File exceeds maximum indexable size ({size_kb} KB > {max_kb} KB).",
        )

    # 2. Check default ignore patterns
    all_ignores = DEFAULT_IGNORE_PATTERNS + (custom_ignores or [])
    for pattern in all_ignores:
        if fnmatch.fnmatch(normalized_path, pattern) or fnmatch.fnmatch(filename, pattern):
            return TreeEntryFilterResult(
                should_index=False,
                reason=f"Matched ignore pattern '{pattern}'.",
            )
        # Directory patterns apply at any depth: "dist/*" also matches "web/dist/bundle.js".
        if pattern.endswith("/*") and f"/{pattern[:-2]}/" in f"/{normalized_path}":
            return TreeEntryFilterResult(
                should_index=False,
                reason=f"Located in ignored directory '{pattern[:-2]}'.",
            )

    # 3. Check extension / exact filename (e.g. Dockerfile, Makefile)
    if filename in {"dockerfile", "makefile", "readme", "gemfile", "rakefile", "go.mod"}:
        return TreeEntryFilterResult(should_index=True, reason="Recognized build/doc filename.")

    dot_idx = filename.rfind(".")
    if dot_idx == -1:
        return TreeEntryFilterResult(
            should_index=False,
            reason="Missing file extension and not a recognized special file.",
        )

    ext = filename[dot_idx:]
    if ext not in INDEXABLE_EXTENSIONS:
        return TreeEntryFilterResult(
            should_index=False,
            reason=f"Unsupported file extension '{ext}'.",
        )

    return TreeEntryFilterResult(should_index=True, reason="Indexable file.")
