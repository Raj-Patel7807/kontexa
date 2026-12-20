"""Split files into retrieval chunks that follow symbol boundaries."""

import hashlib
import re
from dataclasses import dataclass

from kontexa.codeintel.parser import ParsedSymbol

MAX_CHUNK_LINES = 80
MIN_CHUNK_LINES = 8
WINDOW_OVERLAP = 8
MAX_CHUNK_CHARS = 6000

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SUBWORD = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")

Segment = tuple[int, int, int | None]


@dataclass(frozen=True)
class Chunk:
    """An inclusive, 1-based line range; `symbol` indexes the parsed symbols."""

    start_line: int
    end_line: int
    content: str
    symbol: int | None

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()


def identifier_tokens(text: str) -> list[str]:
    """Lower-cased identifiers plus their camelCase and snake_case parts."""
    tokens: list[str] = []
    for word in _WORD.findall(text):
        tokens.append(word.lower())
        parts = [part.lower() for part in _SUBWORD.findall(word)]
        if len(parts) > 1:
            tokens.extend(parts)
    return tokens


def build_search_text(path: str, symbol_name: str, content: str) -> str:
    """Text for the full-text index; the symbol name is repeated to raise its weight."""
    return " ".join(
        identifier_tokens(f"{path} {symbol_name} {symbol_name}") + identifier_tokens(content)
    )


def embedding_text(path: str, symbol_name: str, content: str) -> str:
    """Text to embed: the location gives short snippets useful context."""
    header = f"File: {path}" + (f"\nSymbol: {symbol_name}" if symbol_name else "")
    return f"{header}\n\n{content}"


def chunk_file(content: str, symbols: list[ParsedSymbol]) -> list[Chunk]:
    """Cover every non-blank part of the file with chunks."""
    lines = content.split("\n")
    children: dict[int | None, list[int]] = {}
    for index, symbol in enumerate(symbols):
        children.setdefault(symbol.parent, []).append(index)

    chunks: list[Chunk] = []
    for start, end, owner in _merge_small(_split(1, len(lines), None, symbols, children)):
        while start < end and not lines[start - 1].strip():
            start += 1
        while end > start and not lines[end - 1].strip():
            end -= 1
        text = "\n".join(lines[start - 1 : end])
        if text.strip():
            chunks.append(Chunk(start, end, text[:MAX_CHUNK_CHARS], owner))
    return chunks


def _split(
    start: int,
    end: int,
    owner: int | None,
    symbols: list[ParsedSymbol],
    children: dict[int | None, list[int]],
) -> list[Segment]:
    """Keep a range whole if it fits; otherwise split at the symbols nested in it."""
    nested = children.get(owner, [])
    if end - start < MAX_CHUNK_LINES and (owner is not None or not nested):
        return [(start, end, owner)]
    if not nested:
        step = MAX_CHUNK_LINES - WINDOW_OVERLAP
        return [
            (at, min(at + MAX_CHUNK_LINES - 1, end), owner)
            for at in range(start, end - WINDOW_OVERLAP + 1, step)
        ]
    segments: list[Segment] = []
    cursor = start
    for index in nested:
        symbol = symbols[index]
        if symbol.start_line < cursor or symbol.end_line > end:
            continue  # several definitions share a line
        if symbol.start_line > cursor:
            segments.extend(_split(cursor, symbol.start_line - 1, owner, symbols, {}))
        segments.extend(_split(symbol.start_line, symbol.end_line, index, symbols, children))
        cursor = symbol.end_line + 1
    if cursor <= end:
        segments.extend(_split(cursor, end, owner, symbols, {}))
    return segments


def _merge_small(segments: list[Segment]) -> list[Segment]:
    """Join neighbouring small segments of the same owner, such as constants and imports."""
    merged: list[Segment] = []
    for start, end, owner in segments:
        if merged:
            last_start, last_end, last_owner = merged[-1]
            small = min(end - start, last_end - last_start) + 1 < MIN_CHUNK_LINES
            fits = end - last_start < MAX_CHUNK_LINES
            if small and fits and last_owner == owner and last_end + 1 == start:
                merged[-1] = (last_start, end, owner)
                continue
        merged.append((start, end, owner))
    return merged
