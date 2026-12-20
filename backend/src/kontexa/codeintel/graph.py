"""Resolve raw references into edges between files and symbols, and rank symbols by use."""

import posixpath
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath

# A callee name shared by more definitions than this is too common to link (get, run, main).
MAX_AMBIGUOUS_TARGETS = 4
_TYPE_KINDS = {"class", "interface", "struct", "enum", "type"}
_INDEX_FILES = {"index", "__init__", "mod"}


@dataclass(frozen=True)
class SymbolNode:
    """The parts of a stored symbol that resolution needs."""

    id: uuid.UUID
    file_id: uuid.UUID
    name: str
    kind: str


@dataclass(frozen=True)
class FileNode:
    """A file with its raw references; `symbols` is in the order the parser produced them."""

    id: uuid.UUID
    path: str
    language: str
    references: dict
    symbols: list[SymbolNode]


@dataclass(frozen=True)
class Edge:
    """A resolved relation, or an import of an external package when there is no target."""

    kind: str
    source_file_id: uuid.UUID
    source_symbol_id: uuid.UUID | None
    target_file_id: uuid.UUID | None
    target_symbol_id: uuid.UUID | None
    target_name: str
    line: int
    confidence: float


def _stem(path: str) -> str:
    return str(PurePosixPath(path).with_suffix(""))


class _ImportResolver:
    """Maps import strings to repository files by path suffix."""

    def __init__(self, files: list[FileNode]) -> None:
        self._by_stem: dict[str, list[FileNode]] = defaultdict(list)
        self._exact: dict[str, FileNode] = {}
        for file in files:
            stem = _stem(file.path)
            self._add(stem, file)
            if PurePosixPath(stem).name in _INDEX_FILES:
                self._add(posixpath.dirname(stem), file)
            if file.language == "go":
                self._add(posixpath.dirname(stem), file)

    def _add(self, stem: str, file: FileNode) -> None:
        if not stem:
            return
        self._exact.setdefault(stem, file)
        parts = stem.split("/")
        for start in range(len(parts)):
            self._by_stem["/".join(parts[start:])].append(file)

    def resolve(self, source: FileNode, module: str) -> FileNode | None:
        """The file an import refers to, or None for external packages."""
        for stem, exact in _candidate_stems(source, module):
            if exact:
                match = self._exact.get(stem)
                if match is not None and match.id != source.id:
                    return match
                continue
            matches = [f for f in self._by_stem.get(stem, []) if f.id != source.id]
            if matches:
                # Several roots can contain the same suffix; prefer the closest one.
                return max(
                    matches, key=lambda f: len(posixpath.commonprefix([f.path, source.path]))
                )
        return None


def _candidate_stems(source: FileNode, module: str) -> list[tuple[str, bool]]:
    """Extension-less paths an import may mean, and whether each must match from the root."""
    folder = posixpath.dirname(source.path)
    if source.language == "python":
        if module.startswith("."):
            name = module.lstrip(".")
            levels_up = len(module) - len(name) - 1
            parts = folder.split("/") if folder else []
            base = "/".join(parts[: len(parts) - levels_up])
            return [(posixpath.join(base, name.replace(".", "/")).rstrip("/"), True)]
        return [(module.replace(".", "/"), False)]
    if source.language in {"javascript", "typescript", "tsx"}:
        if module.startswith("."):
            stem = posixpath.normpath(posixpath.join(folder, module))
            return [(stem, True), (_stem(stem), True)]
        # Path aliases such as "@/lib/api"; bare names are npm packages.
        return [(module[2:], False)] if module.startswith(("@/", "~/")) else []
    if source.language in {"c", "cpp"}:
        stem = _stem(module)
        return [(posixpath.normpath(posixpath.join(folder, stem)), True), (stem, False)]
    if source.language == "go":
        # Drop the host and owner of a module path: example.com/owner/repo/pkg/util. Paths
        # without a host may be from the standard library, so their last part is not enough.
        parts = module.split("/")
        last = len(parts) if "." in parts[0] else len(parts) - 1
        return [("/".join(parts[start:]), False) for start in range(last)]
    if source.language == "rust":
        parts = [p for p in module.split("::") if p not in {"crate", "self", "super"}]
        return [("/".join(parts[:end]), False) for end in range(len(parts), 0, -1)]
    if source.language in {"java", "csharp", "php"}:
        return [(module.replace("\\", "/").replace(".", "/"), False)]
    return []


def build_edges(files: list[FileNode]) -> list[Edge]:
    """Link every file's calls, imports and base types to their targets."""
    resolver = _ImportResolver(files)
    by_name: dict[str, list[SymbolNode]] = defaultdict(list)
    for file in files:
        for symbol in file.symbols:
            by_name[symbol.name].append(symbol)

    edges: list[Edge] = []
    for file in files:
        import_edges = _import_edges(file, resolver)
        edges.extend(import_edges)
        imported = {e.target_file_id for e in import_edges if e.target_file_id}
        seen: set[tuple] = set()
        for kind, key in (("calls", "calls"), ("inherits", "bases")):
            for name, line, source in file.references.get(key, []):
                origin = file.symbols[source].id if source is not None else None
                for target, confidence in _match(by_name, name, file, imported, kind):
                    if (kind, origin, target.id) in seen or target.id == origin:
                        continue
                    seen.add((kind, origin, target.id))
                    edges.append(
                        Edge(
                            kind, file.id, origin, target.file_id, target.id, name, line, confidence
                        )
                    )
    return edges


def _import_edges(file: FileNode, resolver: _ImportResolver) -> list[Edge]:
    """One edge per imported file or external package."""
    by_line: dict[int, list[str]] = defaultdict(list)
    for name, line, _ in file.references.get("imports", []):
        by_line[line].append(name)
    edges: dict[object, Edge] = {}
    for line, names in by_line.items():
        targets = {name: resolver.resolve(file, name) for name in names}
        if not any(targets.values()):
            # `from pkg import name` is recorded as `pkg` and `pkg.name`; keep the package.
            targets = {names[0]: None} if len(names) > 1 and "." in names[-1] else targets
        for name, target in targets.items():
            if target is None and any(targets.values()):
                continue
            edges.setdefault(
                target.id if target else name,
                Edge(
                    "imports", file.id, None, target.id if target else None, None, name, line, 1.0
                ),
            )
    return list(edges.values())


def _match(
    by_name: dict[str, list[SymbolNode]],
    name: str,
    file: FileNode,
    imported: set[uuid.UUID],
    kind: str,
) -> list[tuple[SymbolNode, float]]:
    """Definitions a name may refer to: same file first, then imports, then the repository."""
    candidates = by_name.get(name, [])
    if kind == "inherits":
        candidates = [s for s in candidates if s.kind in _TYPE_KINDS]
    for scope, certain, ambiguous in (
        ([s for s in candidates if s.file_id == file.id], 1.0, 0.7),
        ([s for s in candidates if s.file_id in imported], 0.95, 0.6),
        (candidates, 0.5, 0.3),
    ):
        if scope:
            if len(scope) > MAX_AMBIGUOUS_TARGETS:
                return []
            return [(s, certain if len(scope) == 1 else ambiguous) for s in scope]
    return []


def rank_symbols(symbol_ids: list[uuid.UUID], edges: list[Edge]) -> dict[uuid.UUID, float]:
    """PageRank over symbol edges, scaled so that the highest score is 1.0."""
    if not symbol_ids:
        return {}
    outgoing: dict[uuid.UUID, list[tuple[uuid.UUID, float]]] = defaultdict(list)
    for edge in edges:
        if edge.source_symbol_id and edge.target_symbol_id:
            outgoing[edge.source_symbol_id].append((edge.target_symbol_id, edge.confidence))
    total, damping = len(symbol_ids), 0.85
    rank = dict.fromkeys(symbol_ids, 1.0 / total)
    for _ in range(20):
        dangling = sum(score for node, score in rank.items() if node not in outgoing)
        updated = dict.fromkeys(symbol_ids, (1 - damping + damping * dangling) / total)
        for node, targets in outgoing.items():
            weight = sum(confidence for _, confidence in targets)
            for target, confidence in targets:
                updated[target] += damping * rank[node] * confidence / weight
        rank = updated
    highest = max(rank.values())
    return {node: score / highest for node, score in rank.items()}
