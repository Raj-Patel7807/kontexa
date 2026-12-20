"""Extract symbols, calls, imports and base types from source code with tree-sitter."""

import re
from dataclasses import dataclass, field

from tree_sitter import Node

from kontexa.codeintel.languages import GRAMMARS, Grammar, create_parser

_TRAILING_IDENTIFIER = re.compile(r"([A-Za-z_$][\w$]*)\W*$")
_IDENTIFIER = re.compile(r"[A-Za-z_][\w.]*")
_QUOTED = re.compile(r"""["'<]([^"'>]+)["'>]""")
_FUNCTION_VALUES = {"arrow_function", "function_expression", "generator_function"}
_SCOPING_KINDS = {"class", "interface", "struct", "module", "type"}


@dataclass
class ParsedSymbol:
    """A definition. `parent` is the index of the enclosing symbol in ParsedFile.symbols."""

    name: str
    qualified_name: str
    kind: str
    start_line: int
    end_line: int
    signature: str
    docstring: str | None
    parent: int | None


@dataclass
class Reference:
    """A name used somewhere: a callee, an imported module or a base type."""

    name: str
    line: int
    source: int | None = None  # index of the enclosing symbol


@dataclass
class ParsedFile:
    """Everything extracted from one file."""

    symbols: list[ParsedSymbol] = field(default_factory=list)
    calls: list[Reference] = field(default_factory=list)
    imports: list[Reference] = field(default_factory=list)
    bases: list[Reference] = field(default_factory=list)
    has_errors: bool = False


def parse_source(language: str, content: str) -> ParsedFile:
    """Parse one file. Languages without a grammar yield an empty result."""
    grammar = GRAMMARS.get(language)
    if grammar is None:
        return ParsedFile()
    root = create_parser(language).parse(content.encode("utf-8")).root_node
    parsed = ParsedFile(has_errors=root.has_error)

    # (node, enclosing symbol index, scope name); an explicit stack survives deep nesting.
    stack: list[tuple[Node, int | None, str]] = [(root, None, "")]
    while stack:
        node, owner, scope = stack.pop()
        kind = _symbol_kind(node, grammar, language)
        if kind and (name := _symbol_name(node)):
            owner, scope = _add_symbol(parsed, node, kind, name, owner, scope)
            _add_bases(parsed, node, grammar, owner)
        elif node.type in grammar.scopes:
            target = node.child_by_field_name(grammar.scopes[node.type])
            scope = _last_identifier(_text(target)) if target else scope
        elif node.type in grammar.calls:
            callee = node.child_by_field_name(grammar.calls[node.type])
            if callee and (name := _last_identifier(_text(callee))):
                parsed.calls.append(Reference(name, _line(node), owner))
                if name == "require" and language == "javascript":
                    _add_quoted_import(parsed, node)
        if node.type in grammar.imports:
            _add_imports(parsed, node, language)
        stack.extend((child, owner, scope) for child in reversed(node.named_children))
    return parsed


def _text(node: Node | None) -> str:
    return node.text.decode("utf-8", "replace") if node is not None and node.text else ""


def _line(node: Node) -> int:
    return node.start_point[0] + 1


def _last_identifier(text: str) -> str:
    # Drop call arguments and generics at the end so `a(1).b<T>` yields `b`.
    text = re.sub(r"<[^<>]*>$", "", text.strip())
    match = _TRAILING_IDENTIFIER.search(text)
    return match.group(1) if match else ""


def _symbol_kind(node: Node, grammar: Grammar, language: str) -> str | None:
    kind = grammar.symbols.get(node.type)
    if kind is None:
        # const name = () => {}
        is_variable = node.type == "variable_declarator" and "_declaration" in (
            node.parent.type if node.parent else ""
        )
        value = node.child_by_field_name("value") if is_variable else None
        return "function" if value is not None and value.type in _FUNCTION_VALUES else None
    if language in {"c", "cpp"} and kind in {"struct", "enum", "class"}:
        # `struct foo x;` only refers to the type; a definition has a body.
        return kind if node.child_by_field_name("body") else None
    if language == "go" and node.type == "type_spec":
        spec = node.child_by_field_name("type")
        go_kinds = {"struct_type": "struct", "interface_type": "interface"}
        return go_kinds.get(spec.type, "type") if spec else "type"
    return kind


def _symbol_name(node: Node) -> str:
    name = node.child_by_field_name("name")
    if name is not None:
        return _text(name)
    # C and C++ functions: unwrap pointer and reference declarators down to the name.
    declarator = node.child_by_field_name("declarator")
    while declarator is not None:
        inner = declarator.child_by_field_name("declarator")
        if inner is None:
            break
        declarator = inner
    return _text(declarator).strip("*& ")


def _add_symbol(
    parsed: ParsedFile, node: Node, kind: str, name: str, owner: int | None, scope: str
) -> tuple[int, str]:
    receiver = node.child_by_field_name("receiver")
    if node.type == "method_declaration" and receiver is not None:  # Go
        scope = _last_identifier(re.sub(r"\[.*?\]", "", _text(receiver)))
    in_type = owner is not None and parsed.symbols[owner].kind in _SCOPING_KINDS
    if kind == "function" and (in_type or (scope and owner is None)):
        kind = "method"
    name = name.replace("::", ".")
    outer = _definition_node(node)
    parsed.symbols.append(
        ParsedSymbol(
            name=name.rsplit(".", 1)[-1],
            qualified_name=f"{scope}.{name}" if scope else name,
            kind=kind,
            start_line=_line(outer),
            end_line=outer.end_point[0] + 1,
            signature=_signature(node),
            docstring=_docstring(node, outer),
            parent=owner,
        )
    )
    return len(parsed.symbols) - 1, parsed.symbols[-1].qualified_name


def _definition_node(node: Node) -> Node:
    """Widen a definition to include its decorators, `export` and `const`."""
    wrappers = {
        "decorated_definition",
        "export_statement",
        "lexical_declaration",
        "variable_declaration",
        "type_declaration",
    }
    while node.parent is not None and node.parent.type in wrappers:
        if node.parent.type == "type_declaration" and node.parent.named_child_count > 1:
            break
        node = node.parent
    return node


def _signature(node: Node) -> str:
    body = node.child_by_field_name("body")
    value = node.child_by_field_name("value")
    if body is None and value is not None:
        body = value.child_by_field_name("body")
    raw = node.text or b""
    if body is not None:
        raw = raw[: body.start_byte - node.start_byte]
    text = raw.decode("utf-8", "replace")
    if body is None:
        text = text.split("\n", 1)[0]
    return re.sub(r"\s+", " ", text).strip().rstrip("{:").strip()[:300]


def _docstring(node: Node, outer: Node) -> str | None:
    body = node.child_by_field_name("body")
    if body is not None and body.type == "block" and body.named_child_count:
        first = body.named_children[0]
        is_statement = first.type == "expression_statement" and first.named_child_count
        literal = first.named_children[0] if is_statement else first
        if literal.type == "string":
            return _text(literal).strip("rRuUbB\"' \n")[:500] or None
    comments: list[str] = []
    previous, above = outer.prev_named_sibling, outer.start_point[0] - 1
    while previous is not None and "comment" in previous.type and previous.end_point[0] >= above:
        comments.append(_text(previous))
        above = previous.start_point[0] - 1
        previous = previous.prev_named_sibling
    raw_lines = [line for comment in reversed(comments) for line in comment.split("\n")]
    lines = [re.sub(r"^[\s/*#!]+|[\s*/]+$", "", line) for line in raw_lines]
    return "\n".join(line for line in lines if line)[:500] or None


def _add_bases(parsed: ParsedFile, node: Node, grammar: Grammar, owner: int) -> None:
    if parsed.symbols[owner].kind not in {"class", "interface", "struct"}:
        return
    for child in node.named_children:
        if child.type not in grammar.bases:
            continue
        text = re.sub(r"<[^<>]*>|\w+\s*=\s*[\w.]+", " ", _text(child))  # generics, metaclass=
        text = re.sub(r"\b(extends|implements|public|private|protected|virtual)\b", " ", text)
        for name in _IDENTIFIER.findall(text):
            parsed.bases.append(Reference(name.rsplit(".", 1)[-1], _line(child), owner))


def _add_quoted_import(parsed: ParsedFile, node: Node) -> None:
    if match := _QUOTED.search(_text(node)):
        parsed.imports.append(Reference(match.group(1), _line(node)))


def _add_imports(parsed: ParsedFile, node: Node, language: str) -> None:
    line = _line(node)
    if language == "python":
        names = [_text(n).split(" as ")[0].strip() for n in node.children_by_field_name("name")]
        if node.type == "import_from_statement":
            module = _text(node.child_by_field_name("module_name"))
            # `from pkg import module` may name a file, so record the joined path too.
            joiner = "" if module.endswith(".") else "."
            names = [module, *(f"{module}{joiner}{name}" for name in names)]
        parsed.imports.extend(Reference(name, line) for name in names)
    elif language in {"javascript", "typescript", "tsx"}:
        source = node.child_by_field_name("source")
        if source is not None:
            parsed.imports.append(Reference(_text(source).strip("\"'`"), line))
    elif language in {"go", "c", "cpp"}:
        _add_quoted_import(parsed, node)
    else:
        text = re.sub(r"^\s*(?:(?:import|using|use|static|pub)\s+)+", "", _text(node))
        text = re.sub(r"\s+as\s+.*|[{*;].*$", "", text, flags=re.S).strip().strip(".:\\")
        if text:
            parsed.imports.append(Reference(text, line))
