"""Parsing, dependency graph, chunking and filtering."""

import uuid

import pytest

from kontexa.codeintel.chunker import MAX_CHUNK_LINES, chunk_file, identifier_tokens
from kontexa.codeintel.filters import is_path_indexable
from kontexa.codeintel.graph import FileNode, SymbolNode, build_edges, rank_symbols
from kontexa.codeintel.languages import detect_language
from kontexa.codeintel.parser import parse_source

SNIPPETS = {
    "python": ("class A(Base):\n    def run(self):\n        helper()\n", ["A", "A.run"], "helper"),
    "javascript": ("const run = () => { helper(); };\n", ["run"], "helper"),
    "typescript": ("export class A { run(): void { helper(); } }\n", ["A", "A.run"], "helper"),
    "tsx": ("export function A() { return <B x={helper()} />; }\n", ["A"], "helper"),
    "go": ("package m\nfunc (s *A) Run() { helper() }\n", ["A.Run"], "helper"),
    "rust": ("struct A;\nimpl A { fn run() { helper(); } }\n", ["A", "A.run"], "helper"),
    "java": ("class A { void run() { helper(); } }\n", ["A", "A.run"], "helper"),
    "c": ("int *run(int x) { return helper(x); }\n", ["run"], "helper"),
    "cpp": ("class A { void run() { helper(); } };\n", ["A", "A.run"], "helper"),
    "csharp": ("class A { void Run() { Helper(); } }\n", ["A", "A.Run"], "Helper"),
    "ruby": ("class A\n  def run\n    helper(1)\n  end\nend\n", ["A", "A.run"], "helper"),
    "php": ("<?php class A { function run() { helper(); } }\n", ["A", "A.run"], "helper"),
}


@pytest.mark.parametrize("language", SNIPPETS)
def test_symbols_and_calls(language: str) -> None:
    code, names, call = SNIPPETS[language]
    parsed = parse_source(language, code)
    assert not parsed.has_errors
    assert [s.qualified_name for s in parsed.symbols] == names
    assert [c.name for c in parsed.calls] == [call]
    assert parsed.calls[0].source == len(names) - 1


def test_symbol_details() -> None:
    code = '@app.get("/")\ndef index(a, b=1):\n    """Entry."""\n    return a\n'
    symbol = parse_source("python", code).symbols[0]
    assert (symbol.start_line, symbol.end_line) == (1, 4)
    assert symbol.signature == "def index(a, b=1)"
    assert symbol.docstring == "Entry."


def test_unsupported_and_broken_code() -> None:
    assert parse_source("markdown", "# Title").symbols == []
    assert parse_source("python", "def broken(:\n").has_errors


def graph(files: dict[str, str]) -> tuple[list[FileNode], set[tuple[str, str, str]]]:
    """Build edges for files and describe them by name."""
    nodes = []
    names: dict[uuid.UUID, str] = {}
    for path, code in files.items():
        language = detect_language(path)
        parsed = parse_source(language, code)
        file_id = uuid.uuid4()
        names[file_id] = path
        symbols = [SymbolNode(uuid.uuid4(), file_id, s.name, s.kind) for s in parsed.symbols]
        names |= {n.id: s.qualified_name for n, s in zip(symbols, parsed.symbols, strict=True)}
        references = {
            key: [(r.name, r.line, r.source) for r in getattr(parsed, key)]
            for key in ("calls", "imports", "bases")
        }
        nodes.append(FileNode(file_id, path, language, references, symbols))
    edges = {
        (
            e.kind,
            names[e.source_symbol_id or e.source_file_id],
            names.get(e.target_symbol_id or e.target_file_id, f"external:{e.target_name}"),  # type: ignore[arg-type]
        )
        for e in build_edges(nodes)
    }
    return nodes, edges


def test_edges_follow_imports() -> None:
    _, edges = graph(
        {
            "app/main.py": "from app.store import save\nimport requests\ndef run():\n    save()\n",
            "app/store.py": "class Base: pass\nclass Store(Base): pass\ndef save(): pass\n",
            "other/store.py": "def save(): pass\n",
        }
    )
    assert ("imports", "app/main.py", "app/store.py") in edges
    assert ("imports", "app/main.py", "external:requests") in edges
    assert ("inherits", "Store", "Base") in edges
    assert ("calls", "run", "save") in edges
    assert len([e for e in edges if e[0] == "calls"]) == 1


@pytest.mark.parametrize(
    ("source", "code", "target"),
    [
        ("a/b/c.py", "from ..d import x\n", "a/d.py"),
        ("a/b/c.py", "from . import d\n", "a/b/d.py"),
        ("src/a.ts", 'import x from "./lib";\n', "src/lib/index.ts"),
        ("src/a.ts", 'import x from "./util.js";\n', "src/util.ts"),
        ("src/a.ts", 'import x from "@/lib/api";\n', "src/lib/api.ts"),
        ("cmd/main.go", 'package main\nimport "example.com/me/app/store"\n', "store/db.go"),
        ("src/main.rs", "use crate::store::Db;\n", "src/store.rs"),
        ("src/a/Main.java", "import com.x.Store;\n", "src/com/x/Store.java"),
        ("src/main.c", '#include "store.h"\n', "src/store.h"),
    ],
)
def test_import_resolution(source: str, code: str, target: str) -> None:
    _, edges = graph({source: code, target: ""})
    assert ("imports", source, target) in edges


def test_ambiguous_names_are_not_linked() -> None:
    files = {f"m{i}.py": "def get(): pass\n" for i in range(6)}
    _, edges = graph(files | {"main.py": "get()\n"})
    assert not edges


def test_rank_prefers_used_symbols() -> None:
    nodes, _ = graph({"a.py": "def a():\n    c()\ndef b():\n    c()\ndef c(): pass\n"})
    ids = [s.id for s in nodes[0].symbols]
    ranks = rank_symbols(ids, build_edges(nodes))
    assert ranks[ids[2]] == 1.0 > ranks[ids[0]]
    assert rank_symbols([], []) == {}


def test_chunks_cover_the_file_and_follow_symbols() -> None:
    body = "".join(f"    x{i} = {i}\n" for i in range(50))
    code = f"import os\n\n\ndef first():\n{body}\n\ndef second():\n{body}"
    parsed = parse_source("python", code)
    chunks = chunk_file(code, parsed.symbols)
    assert [c.symbol for c in chunks] == [None, 0, 1]
    covered = {n for c in chunks for n in range(c.start_line, c.end_line + 1)}
    missing = [n for n, line in enumerate(code.split("\n"), 1) if line.strip() and n not in covered]
    assert missing == []


def test_long_symbols_are_split_with_overlap() -> None:
    code = "def long():\n" + "".join(f"    x{i} = {i}\n" for i in range(300))
    chunks = chunk_file(code, parse_source("python", code).symbols)
    assert len(chunks) > 3
    assert all(c.end_line - c.start_line < MAX_CHUNK_LINES for c in chunks)
    assert all(a.end_line >= b.start_line for a, b in zip(chunks, chunks[1:], strict=False))


def test_identifier_tokens() -> None:
    assert identifier_tokens("parseHTMLDoc user_id") == [
        "parsehtmldoc", "parse", "html", "doc", "user_id", "user", "id",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/app.py", True),
        ("web/dist/app.js", False),
        ("node_modules/x.js", False),
        ("package-lock.json", False),
        ("lib/jquery.min.js", False),
        (".env", False),
        ("Dockerfile", True),
        ("logo.png", False),
    ],
)
def test_filters(path: str, expected: bool) -> None:
    assert is_path_indexable(path, 100, 1000).should_index is expected


def test_large_files_are_skipped() -> None:
    assert not is_path_indexable("a.py", 2000, 1000).should_index
