"""Language-aware code parsing, AST symbol extraction, and import analysis."""

import ast
import enum
import logging
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

logger = logging.getLogger(__name__)


class SymbolKind(enum.StrEnum):
    """Categorization of extracted code symbols."""

    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    INTERFACE = "interface"
    VARIABLE = "variable"
    CONSTANT = "constant"
    MODULE = "module"
    ROUTE = "route"


@dataclass
class CodeSymbol:
    """A semantic code symbol extracted from source code."""

    name: str
    kind: SymbolKind
    line_start: int
    line_end: int
    parent_symbol: str | None = None
    docstring: str | None = None
    signature: str | None = None


@dataclass
class ParsedCodeFile:
    """Structured code analysis result for an indexed source file."""

    path: str
    language: str
    symbols: list[CodeSymbol] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    total_lines: int = 0
    parse_success: bool = True
    error: str | None = None


def detect_language(path: str) -> str:
    """Detect source code programming language from file path extension."""
    filename = PurePosixPath(path).name.lower()
    dot_idx = filename.rfind(".")
    if dot_idx == -1:
        if filename in {"dockerfile", "makefile"}:
            return filename
        return "text"

    ext = filename[dot_idx:]
    mapping = {
        ".py": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".go": "go",
        ".rs": "rust",
        ".java": "java",
        ".c": "c",
        ".cpp": "cpp",
        ".h": "c",
        ".hpp": "cpp",
        ".cs": "csharp",
        ".rb": "ruby",
        ".php": "php",
        ".sql": "sql",
        ".sh": "bash",
        ".bash": "bash",
        ".md": "markdown",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".toml": "toml",
    }
    return mapping.get(ext, "text")


class PythonAstParser:
    """Extract symbols and imports from Python source code using standard library `ast`."""

    @staticmethod
    def parse(path: str, code: str) -> ParsedCodeFile:
        total_lines = len(code.splitlines())
        try:
            tree = ast.parse(code, filename=path)
        except SyntaxError as e:
            logger.debug("Python syntax error in %s: %s", path, e)
            # Fallback to regex extraction on syntax failure
            return RegexFallbackParser.parse(path, code, language="python")

        symbols: list[CodeSymbol] = []
        imports: list[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                for alias in node.names:
                    imports.append(f"{mod}.{alias.name}" if mod else alias.name)

        # Inspect top-level and nested classes and functions
        for node in tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                line_end = getattr(node, "end_lineno", node.lineno)
                doc = ast.get_docstring(node)
                sig = f"def {node.name}(...)"
                symbols.append(
                    CodeSymbol(
                        name=node.name,
                        kind=SymbolKind.FUNCTION,
                        line_start=node.lineno,
                        line_end=line_end or node.lineno,
                        docstring=doc,
                        signature=sig,
                    )
                )
            elif isinstance(node, ast.ClassDef):
                line_end = getattr(node, "end_lineno", node.lineno)
                doc = ast.get_docstring(node)
                symbols.append(
                    CodeSymbol(
                        name=node.name,
                        kind=SymbolKind.CLASS,
                        line_start=node.lineno,
                        line_end=line_end or node.lineno,
                        docstring=doc,
                        signature=f"class {node.name}",
                    )
                )
                # Inspect methods inside class
                for item in node.body:
                    if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                        item_end = getattr(item, "end_lineno", item.lineno)
                        item_doc = ast.get_docstring(item)
                        symbols.append(
                            CodeSymbol(
                                name=f"{node.name}.{item.name}",
                                kind=SymbolKind.METHOD,
                                line_start=item.lineno,
                                line_end=item_end or item.lineno,
                                parent_symbol=node.name,
                                docstring=item_doc,
                                signature=f"def {item.name}(...)",
                            )
                        )

        return ParsedCodeFile(
            path=path,
            language="python",
            symbols=symbols,
            imports=sorted(set(imports)),
            total_lines=total_lines,
            parse_success=True,
        )


class RegexFallbackParser:
    """Robust multi-language symbol and import extractor using tailored regular expressions."""

    PATTERNS: dict[str, dict[str, str]] = {
        "typescript": {
            "function": r"(?:export\s+)?(?:async\s+)?function\s+([A-Za-z0-9_$]+)\s*\(",
            "arrow_func": (
                r"(?:export\s+)?const\s+([A-Za-z0-9_$]+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>"
            ),
            "class": r"(?:export\s+)?class\s+([A-Za-z0-9_$]+)",
            "interface": r"(?:export\s+)?interface\s+([A-Za-z0-9_$]+)",
            "import": r'import\s+(?:[\w*\s{},$]+from\s+)?[\'"]([^\'"]+)[\'"]',
        },
        "javascript": {
            "function": r"(?:export\s+)?(?:async\s+)?function\s+([A-Za-z0-9_$]+)\s*\(",
            "arrow_func": (
                r"(?:export\s+)?const\s+([A-Za-z0-9_$]+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>"
            ),
            "class": r"(?:export\s+)?class\s+([A-Za-z0-9_$]+)",
            "import": (
                r'import\s+(?:[\w*\s{},$]+from\s+)?[\'"]([^\'"]+)[\'"]|'
                r'require\([\'"]([^\'"]+)[\'"]\)'
            ),
        },
        "go": {
            "function": r"func\s+(?:\([^)]+\)\s+)?([A-Za-z0-9_]+)\s*\(",
            "class": r"type\s+([A-Za-z0-9_]+)\s+struct",
            "interface": r"type\s+([A-Za-z0-9_]+)\s+interface",
            "import": r'import\s+(?:\(([^)]+)\)|"([^"]+)")',
        },
        "rust": {
            "function": r"(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z0-9_]+)\s*\(",
            "class": r"(?:pub\s+)?struct\s+([A-Za-z0-9_]+)",
            "interface": r"(?:pub\s+)?trait\s+([A-Za-z0-9_]+)",
            "import": r"use\s+([^;]+);",
        },
        "java": {
            "function": (
                r"(?:public|protected|private|static|\s)+[\w<>\[\]]+\s+([A-Za-z0-9_$]+)"
                r"\s*\([^)]*\)\s*(?:throws\s+[\w,\s]+)?\s*\{"
            ),
            "class": r"(?:public|protected|private|\s)+class\s+([A-Za-z0-9_$]+)",
            "interface": r"(?:public|protected|private|\s)+interface\s+([A-Za-z0-9_$]+)",
            "import": r"import\s+([\w.]+);",
        },
    }

    @classmethod
    def parse(cls, path: str, code: str, language: str) -> ParsedCodeFile:
        lines = code.splitlines()
        total_lines = len(lines)
        symbols: list[CodeSymbol] = []
        imports: list[str] = []

        patterns = cls.PATTERNS.get(language, {})
        if not patterns:
            # Graceful degradation for unsupported or plain text files
            return ParsedCodeFile(
                path=path,
                language=language,
                symbols=[],
                imports=[],
                total_lines=total_lines,
                parse_success=True,
            )

        for line_no, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("//", "/*", "*", "#")):
                continue

            # Check functions
            for f_key in ("function", "arrow_func"):
                if f_key in patterns:
                    m = re.search(patterns[f_key], stripped)
                    if m:
                        name = m.group(1)
                        symbols.append(
                            CodeSymbol(
                                name=name,
                                kind=SymbolKind.FUNCTION,
                                line_start=line_no,
                                line_end=line_no,
                                signature=stripped[:80],
                            )
                        )
                        break

            # Check classes
            if "class" in patterns:
                m = re.search(patterns["class"], stripped)
                if m:
                    name = m.group(1)
                    symbols.append(
                        CodeSymbol(
                            name=name,
                            kind=SymbolKind.CLASS,
                            line_start=line_no,
                            line_end=line_no,
                            signature=stripped[:80],
                        )
                    )

            # Check interfaces / traits
            if "interface" in patterns:
                m = re.search(patterns["interface"], stripped)
                if m:
                    name = m.group(1)
                    symbols.append(
                        CodeSymbol(
                            name=name,
                            kind=SymbolKind.INTERFACE,
                            line_start=line_no,
                            line_end=line_no,
                            signature=stripped[:80],
                        )
                    )

            # Check imports
            if "import" in patterns:
                m = re.search(patterns["import"], stripped)
                if m:
                    # Capture first non-empty group
                    for g in m.groups():
                        if g:
                            clean_imp = g.strip()
                            if clean_imp:
                                imports.append(clean_imp)

        return ParsedCodeFile(
            path=path,
            language=language,
            symbols=symbols,
            imports=sorted(set(imports)),
            total_lines=total_lines,
            parse_success=True,
        )


def parse_code_file(path: str, code: str) -> ParsedCodeFile:
    """Universal language-aware parser selecting appropriate AST or regex strategies."""
    lang = detect_language(path)
    if lang == "python":
        return PythonAstParser.parse(path, code)
    return RegexFallbackParser.parse(path, code, language=lang)
