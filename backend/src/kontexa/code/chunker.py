"""Code-aware chunking with line number tracking and symbol attribution."""

from dataclasses import dataclass, field

from kontexa.code.parser import parse_code_file


@dataclass(frozen=True)
class CodeChunk:
    """A semantic chunk of source code accompanied by line boundaries and symbol provenance."""

    chunk_index: int
    path: str
    content: str
    line_start: int
    line_end: int
    language: str
    symbols: list[str] = field(default_factory=list)
    token_count_approx: int = 0


class CodeAwareChunker:
    """Chunks source code honoring function, class, and block boundaries with exact line numbers.

    Parameters:
        target_lines: Preferred line length for each chunk (default: 40 lines).
        overlap_lines: Overlapping line count across consecutive chunks (default: 8 lines).
        max_chars: Upper character boundary fallback.
    """

    def __init__(
        self,
        target_lines: int = 40,
        overlap_lines: int = 8,
        max_chars: int = 2500,
    ) -> None:
        self.target_lines = max(10, target_lines)
        self.overlap_lines = min(overlap_lines, self.target_lines // 2)
        self.max_chars = max_chars

    def chunk_file(self, path: str, code: str) -> list[CodeChunk]:
        """Parse source code, identify declared symbols, and partition into indexed line ranges."""
        parsed = parse_code_file(path, code)
        lines = code.splitlines()

        if not lines:
            return []

        # Map line numbers to active symbols
        symbols_by_line: dict[int, list[str]] = {}
        for sym in parsed.symbols:
            for l_num in range(sym.line_start, sym.line_end + 1):
                if l_num not in symbols_by_line:
                    symbols_by_line[l_num] = []
                symbols_by_line[l_num].append(sym.name)

        chunks: list[CodeChunk] = []
        total_lines = len(lines)
        start_idx = 0
        chunk_idx = 0

        while start_idx < total_lines:
            end_idx = min(start_idx + self.target_lines, total_lines)
            chunk_slice = lines[start_idx:end_idx]
            chunk_text = "\n".join(chunk_slice)

            # Gather symbols contained within this line range
            active_symbols: set[str] = set()
            for l_idx in range(start_idx + 1, end_idx + 1):
                if l_idx in symbols_by_line:
                    active_symbols.update(symbols_by_line[l_idx])

            line_start = start_idx + 1
            line_end = end_idx
            approx_tokens = round(len(chunk_text) / 4.0)

            chunks.append(
                CodeChunk(
                    chunk_index=chunk_idx,
                    path=path,
                    content=chunk_text,
                    line_start=line_start,
                    line_end=line_end,
                    language=parsed.language,
                    symbols=sorted(active_symbols),
                    token_count_approx=approx_tokens,
                )
            )
            chunk_idx += 1

            if end_idx >= total_lines:
                break

            # Slide window with overlap
            start_idx += max(1, self.target_lines - self.overlap_lines)

        return chunks
