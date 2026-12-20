"""Deterministic checks for common defects. They need no model and give exact locations."""

import ast
import re
from collections.abc import Iterator

from kontexa.analysis.schemas import Category, Severity
from kontexa.core.secrets import find_secrets

_SQL = re.compile(r"\s*(select|insert\s+into|update|delete\s+from)\s", re.IGNORECASE)
_SECRET_NAME = re.compile(r"(password|passwd|secret|api_?key|access_?token|private_?key)", re.I)
_PLACEHOLDER = re.compile(r"^$|example|change|your|test|dummy|placeholder|[<{$*]|\s", re.I)
_TERMINAL = (ast.Return, ast.Raise, ast.Break, ast.Continue)


class StaticFinding:
    """A rule match. `confidence` reflects how often the rule is right."""

    def __init__(
        self,
        rule_id: str,
        line: int,
        severity: Severity,
        category: Category,
        title: str,
        description: str,
        suggestion: str,
        end_line: int | None = None,
        confidence: float = 0.9,
    ) -> None:
        self.rule_id = rule_id
        self.start_line = line
        self.end_line = end_line or line
        self.severity = severity
        self.category = category
        self.title = title
        self.description = description
        self.suggestion = suggestion
        self.confidence = confidence


def run_static_rules(language: str, content: str) -> list[StaticFinding]:
    """Apply all rules for a language, ordered by line."""
    findings = [
        StaticFinding(
            "hardcoded-credential",
            match.line,
            "critical",
            "security",
            f"{match.kind} committed to the repository",
            "Anyone who can read the repository or its history can use this credential.",
            "Revoke it now, then load the replacement from the environment or a secret store.",
            confidence=0.95,
        )
        for match in find_secrets(content)
    ]
    if language == "python":
        try:
            tree = ast.parse(content)
        except (SyntaxError, ValueError, RecursionError):
            tree = None
        if tree is not None:
            for node in ast.walk(tree):
                findings.extend(_python_rules(node))
    elif language in {"javascript", "typescript", "tsx"}:
        findings.extend(_javascript_rules(content))
    return sorted(findings, key=lambda f: f.start_line)


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return f"{_dotted_name(node.value)}.{node.attr}"
    return ""


def _python_rules(node: ast.AST) -> Iterator[StaticFinding]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        defaults = [*node.args.defaults, *(d for d in node.args.kw_defaults if d)]
        for default in defaults:
            if isinstance(default, ast.List | ast.Dict | ast.Set):
                yield StaticFinding(
                    "mutable-default",
                    default.lineno,
                    "medium",
                    "bug",
                    f"Mutable default argument in {node.name}()",
                    "The default object is created once and shared by every call, so changes made "
                    "in one call are visible in the next.",
                    "Use None as the default and create the object inside the function.",
                )
    elif isinstance(node, ast.ExceptHandler):
        names = {_dotted_name(node.type)} if node.type else {""}
        only_pass = all(isinstance(s, ast.Pass) for s in node.body)
        if only_pass and names & {"", "Exception", "BaseException"}:
            yield StaticFinding(
                "swallowed-exception",
                node.lineno,
                "medium",
                "reliability",
                "Exception is silently discarded",
                "Every error in the try block, including programming mistakes, disappears without "
                "a trace.",
                "Catch the specific exceptions you expect, and log anything else.",
                end_line=node.end_lineno,
            )
        elif node.type is None:
            yield StaticFinding(
                "bare-except",
                node.lineno,
                "low",
                "reliability",
                "Bare except also catches KeyboardInterrupt and SystemExit",
                "The process can become impossible to stop cleanly.",
                "Catch Exception or a more specific type.",
            )
    elif isinstance(node, ast.Call):
        yield from _python_call_rules(node)
    elif isinstance(node, ast.Compare):
        for operator, value in zip(node.ops, node.comparators, strict=True):
            literal = isinstance(value, ast.Constant) and isinstance(value.value, str | int | float)
            is_bool = isinstance(value, ast.Constant) and isinstance(value.value, bool)
            if isinstance(operator, ast.Is | ast.IsNot) and literal and not is_bool:
                yield StaticFinding(
                    "is-literal",
                    node.lineno,
                    "medium",
                    "bug",
                    "Identity comparison with a literal",
                    "`is` compares object identity; equal numbers and strings can be different "
                    "objects, so the result depends on interpreter caching.",
                    "Use == or != instead.",
                )
    elif isinstance(node, ast.Assign):
        yield from _python_secret_rule(node)
    for block in (getattr(node, name, None) for name in ("body", "orelse", "finalbody")):
        if not isinstance(block, list):
            continue
        for statement, following in zip(block, block[1:], strict=False):
            if isinstance(statement, _TERMINAL):
                yield StaticFinding(
                    "unreachable-code",
                    following.lineno,
                    "low",
                    "maintainability",
                    "Code is never executed",
                    "It follows a statement that always leaves the block.",
                    "Remove it or correct the control flow above it.",
                )
                break


def _python_call_rules(node: ast.Call) -> Iterator[StaticFinding]:
    name = _dotted_name(node.func)
    keywords = {k.arg: k.value for k in node.keywords if k.arg}

    def is_constant(keyword: str, value: object) -> bool:
        argument = keywords.get(keyword)
        return isinstance(argument, ast.Constant) and argument.value is value

    if name in {"eval", "exec"} and node.args and not isinstance(node.args[0], ast.Constant):
        yield StaticFinding(
            "dynamic-evaluation",
            node.lineno,
            "high",
            "security",
            f"{name}() runs dynamic code",
            "If any part of the argument can be influenced from outside, this executes arbitrary "
            "code.",
            "Use ast.literal_eval for data, or an explicit mapping of allowed operations.",
            confidence=0.8,
        )
    if is_constant("shell", True):
        dynamic = bool(node.args) and not isinstance(node.args[0], ast.Constant)
        yield StaticFinding(
            "shell-true",
            node.lineno,
            "high" if dynamic else "low",
            "security",
            "Command runs through a shell",
            "Shell metacharacters in the command are interpreted, which allows injection when "
            "any part of it comes from input.",
            "Pass a list of arguments and drop shell=True.",
            confidence=0.85 if dynamic else 0.5,
        )
    if is_constant("verify", False):
        yield StaticFinding(
            "tls-verification-disabled",
            node.lineno,
            "high",
            "security",
            "TLS certificate verification is disabled",
            "The connection can be intercepted without any error.",
            "Remove verify=False; pass a CA bundle for private certificates.",
        )
    if name == "yaml.load" and "Loader" not in keywords and len(node.args) < 2:
        yield StaticFinding(
            "unsafe-yaml-load",
            node.lineno,
            "high",
            "security",
            "yaml.load without a safe loader",
            "Loading a crafted document can construct arbitrary Python objects.",
            "Use yaml.safe_load.",
        )
    if isinstance(node.func, ast.Attribute) and node.func.attr in {"execute", "executemany"}:
        query = node.args[0] if node.args else None
        if query is not None and _is_built_sql(query):
            yield StaticFinding(
                "sql-injection",
                node.lineno,
                "critical",
                "security",
                "SQL statement is built from strings",
                "Values inserted into the statement text can change its meaning.",
                "Use placeholders and pass the values as query parameters.",
                confidence=0.85,
            )


def _is_built_sql(node: ast.expr) -> bool:
    """f-string, concatenation, % or .format() whose text starts like a SQL statement."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr != "format":
            return False
        first: ast.expr = node.func.value
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add | ast.Mod):
        first = node
        while isinstance(first, ast.BinOp):
            first = first.left
    elif isinstance(node, ast.JoinedStr):
        if not any(isinstance(v, ast.FormattedValue) for v in node.values):
            return False
        first = node.values[0]
    else:
        return False
    if isinstance(first, ast.JoinedStr) and first.values:
        first = first.values[0]
    return (
        isinstance(first, ast.Constant)
        and isinstance(first.value, str)
        and bool(_SQL.match(first.value))
    )


def _python_secret_rule(node: ast.Assign) -> Iterator[StaticFinding]:
    value = node.value
    if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
        return
    if len(value.value) < 8 or _PLACEHOLDER.search(value.value):
        return
    for target in node.targets:
        if _SECRET_NAME.search(_dotted_name(target).rsplit(".", 1)[-1]):
            yield StaticFinding(
                "hardcoded-secret",
                node.lineno,
                "high",
                "security",
                "Secret is written in the source code",
                "Anyone with access to the code can read it, and changing it needs a deployment.",
                "Load it from the environment or a secret store.",
                confidence=0.7,
            )


_JAVASCRIPT_RULES: list[tuple[re.Pattern[str], str, Severity, Category, str, str, str, float]] = [
    (
        re.compile(r"(?<![\w.])eval\s*\(|new\s+Function\s*\("),
        "dynamic-evaluation",
        "high",
        "security",
        "Dynamic code evaluation",
        "If the argument can be influenced from outside, this executes arbitrary code.",
        "Use JSON.parse for data, or an explicit mapping of allowed operations.",
        0.8,
    ),
    (
        re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*=(?!=)"),
        "unescaped-html",
        "high",
        "security",
        "HTML is inserted without escaping",
        "Script in the inserted value runs in the user's session.",
        "Render text, or sanitise the HTML first.",
        0.65,
    ),
    (
        re.compile(r"catch\s*(\([^)]*\))?\s*\{\s*\}"),
        "swallowed-exception",
        "medium",
        "reliability",
        "Exception is silently discarded",
        "Failures in the try block disappear without a trace.",
        "Handle the error, or log it with a reason why it can be ignored.",
        0.85,
    ),
    (
        re.compile(r"rejectUnauthorized\s*:\s*false"),
        "tls-verification-disabled",
        "high",
        "security",
        "TLS certificate verification is disabled",
        "The connection can be intercepted without any error.",
        "Remove the option; configure a CA for private certificates.",
        0.9,
    ),
    (
        re.compile(r"\.(?:query|execute)\(\s*`\s*(?:select|insert|update|delete)\b[^`]*\$\{", re.I),
        "sql-injection",
        "critical",
        "security",
        "SQL statement is built from strings",
        "Values inserted into the statement text can change its meaning.",
        "Use placeholders and pass the values as query parameters.",
        0.85,
    ),
    (
        re.compile(r"(?<![=!<>])==\s*NaN\b|===\s*NaN\b"),
        "nan-comparison",
        "medium",
        "bug",
        "Comparison with NaN is always false",
        "NaN is not equal to anything, including itself.",
        "Use Number.isNaN().",
        0.95,
    ),
    (
        re.compile(r"\.forEach\(\s*async\b"),
        "async-for-each",
        "medium",
        "bug",
        "forEach does not wait for async callbacks",
        "The code after the loop runs before the work is done, and rejections are unhandled.",
        "Use for...of with await, or Promise.all with map.",
        0.9,
    ),
]


def _javascript_rules(content: str) -> Iterator[StaticFinding]:
    for pattern, rule, severity, category, title, description, fix, confidence in _JAVASCRIPT_RULES:
        for match in pattern.finditer(content):
            line_start = content.rfind("\n", 0, match.start()) + 1
            if content[line_start : match.start()].lstrip().startswith(("//", "*")):
                continue
            yield StaticFinding(
                rule,
                content.count("\n", 0, match.start()) + 1,
                severity,
                category,
                title,
                description,
                fix,
                end_line=content.count("\n", 0, match.end()) + 1,
                confidence=confidence,
            )
