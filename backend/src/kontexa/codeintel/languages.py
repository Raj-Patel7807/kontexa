"""Supported languages and the syntax-tree node types that matter in each of them."""

from dataclasses import dataclass, field
from functools import cache
from pathlib import PurePosixPath

import tree_sitter_c
import tree_sitter_c_sharp
import tree_sitter_cpp
import tree_sitter_go
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_php
import tree_sitter_python
import tree_sitter_ruby
import tree_sitter_rust
import tree_sitter_typescript
from tree_sitter import Language, Parser

EXTENSION_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".hh": "cpp",
    ".cs": "csharp",
    ".rb": "ruby",
    ".php": "php",
    ".md": "markdown",
    ".markdown": "markdown",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".sql": "sql",
    ".sh": "shell",
    ".bash": "shell",
    ".css": "css",
    ".scss": "scss",
    ".html": "html",
    ".vue": "vue",
    ".svelte": "svelte",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".swift": "swift",
    ".scala": "scala",
    ".graphql": "graphql",
    ".proto": "protobuf",
    ".tf": "terraform",
    ".xml": "xml",
    ".ini": "ini",
}
FILENAME_LANGUAGES = {
    "dockerfile": "dockerfile",
    "makefile": "makefile",
    "gemfile": "ruby",
    "rakefile": "ruby",
}


def detect_language(path: str) -> str:
    """Language name for a path, or 'text'."""
    name = PurePosixPath(path).name.lower()
    return FILENAME_LANGUAGES.get(name) or EXTENSION_LANGUAGES.get(
        PurePosixPath(name).suffix, "text"
    )


@dataclass(frozen=True)
class Grammar:
    """Which syntax nodes define symbols, make calls, import modules or name base types."""

    symbols: dict[str, str]  # node type -> symbol kind
    calls: dict[str, str]  # node type -> field holding the callee
    imports: frozenset[str] = frozenset()
    bases: frozenset[str] = frozenset()  # child nodes of a class that list its base types
    # Nodes that scope methods without being a symbol themselves -> field naming the owner.
    scopes: dict[str, str] = field(default_factory=dict)


_JS_SYMBOLS = {
    "function_declaration": "function",
    "generator_function_declaration": "function",
    "class_declaration": "class",
    "method_definition": "method",
}
_JS_CALLS = {"call_expression": "function", "new_expression": "constructor"}
_JAVASCRIPT = Grammar(
    symbols=_JS_SYMBOLS,
    calls=_JS_CALLS,
    imports=frozenset({"import_statement", "export_statement"}),
    bases=frozenset({"class_heritage"}),
)
_TYPESCRIPT = Grammar(
    symbols={
        **_JS_SYMBOLS,
        "abstract_class_declaration": "class",
        "interface_declaration": "interface",
        "type_alias_declaration": "type",
        "enum_declaration": "enum",
    },
    calls=_JS_CALLS,
    imports=frozenset({"import_statement", "export_statement"}),
    bases=frozenset({"class_heritage", "extends_type_clause"}),
)
_C = Grammar(
    symbols={
        "function_definition": "function",
        "struct_specifier": "struct",
        "enum_specifier": "enum",
    },
    calls={"call_expression": "function"},
    imports=frozenset({"preproc_include"}),
)

GRAMMARS: dict[str, Grammar] = {
    "python": Grammar(
        symbols={"function_definition": "function", "class_definition": "class"},
        calls={"call": "function"},
        imports=frozenset({"import_statement", "import_from_statement"}),
        bases=frozenset({"argument_list"}),
    ),
    "javascript": _JAVASCRIPT,
    "typescript": _TYPESCRIPT,
    "tsx": _TYPESCRIPT,
    "go": Grammar(
        symbols={
            "function_declaration": "function",
            "method_declaration": "method",
            "type_spec": "type",
        },
        calls={"call_expression": "function"},
        imports=frozenset({"import_spec"}),
    ),
    "rust": Grammar(
        symbols={
            "function_item": "function",
            "struct_item": "struct",
            "enum_item": "enum",
            "trait_item": "interface",
        },
        calls={"call_expression": "function"},
        imports=frozenset({"use_declaration"}),
        scopes={"impl_item": "type"},
    ),
    "java": Grammar(
        symbols={
            "class_declaration": "class",
            "interface_declaration": "interface",
            "enum_declaration": "enum",
            "record_declaration": "class",
            "method_declaration": "method",
            "constructor_declaration": "method",
        },
        calls={"method_invocation": "name", "object_creation_expression": "type"},
        imports=frozenset({"import_declaration"}),
        bases=frozenset({"superclass", "super_interfaces", "extends_interfaces"}),
    ),
    "c": _C,
    "cpp": Grammar(
        symbols={**_C.symbols, "class_specifier": "class"},
        calls=_C.calls,
        imports=_C.imports,
        bases=frozenset({"base_class_clause"}),
    ),
    "csharp": Grammar(
        symbols={
            "class_declaration": "class",
            "interface_declaration": "interface",
            "struct_declaration": "struct",
            "enum_declaration": "enum",
            "record_declaration": "class",
            "method_declaration": "method",
            "constructor_declaration": "method",
        },
        calls={"invocation_expression": "function", "object_creation_expression": "type"},
        imports=frozenset({"using_directive"}),
        bases=frozenset({"base_list"}),
    ),
    "ruby": Grammar(
        symbols={
            "method": "function",
            "singleton_method": "function",
            "class": "class",
            "module": "module",
        },
        calls={"call": "method"},
        bases=frozenset({"superclass"}),
    ),
    "php": Grammar(
        symbols={
            "function_definition": "function",
            "method_declaration": "method",
            "class_declaration": "class",
            "interface_declaration": "interface",
            "trait_declaration": "class",
        },
        calls={
            "function_call_expression": "function",
            "member_call_expression": "name",
            "scoped_call_expression": "name",
        },
        imports=frozenset({"namespace_use_declaration"}),
        bases=frozenset({"base_clause", "class_interface_clause"}),
    ),
}

_LOADERS = {
    "python": tree_sitter_python.language,
    "javascript": tree_sitter_javascript.language,
    "typescript": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
    "go": tree_sitter_go.language,
    "rust": tree_sitter_rust.language,
    "java": tree_sitter_java.language,
    "c": tree_sitter_c.language,
    "cpp": tree_sitter_cpp.language,
    "csharp": tree_sitter_c_sharp.language,
    "ruby": tree_sitter_ruby.language,
    "php": tree_sitter_php.language_php,
}


@cache
def _language(name: str) -> Language:
    return Language(_LOADERS[name]())


def create_parser(language: str) -> Parser:
    """A new parser; tree-sitter parsers must not be shared between threads."""
    return Parser(_language(language))
