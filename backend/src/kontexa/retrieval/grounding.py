"""Turn evidence into prompt context and check the citations in an answer against it."""

import re
from collections.abc import Iterable

from kontexa.ai.structured import fence
from kontexa.retrieval.search import Evidence

MAX_CONTEXT_CHARS = 60_000
_CITATION = re.compile(r"\[([^\[\]\s:]+):(\d+)(?:-(\d+))?\]")


def number_lines(content: str, start: int = 1) -> str:
    """Prefix each line with its number so a model can refer to exact lines."""
    return "\n".join(f"{start + i}| {line}" for i, line in enumerate(content.split("\n")))


def render_evidence(evidence: Iterable[Evidence]) -> str:
    """Fenced excerpts with line numbers, up to the context budget."""
    parts: list[str] = []
    used = 0
    for item in evidence:
        label = f"{item.path}:{item.start_line}-{item.end_line}"
        block = fence(label, number_lines(item.content, item.start_line))
        if used + len(block) > MAX_CONTEXT_CHARS:
            break
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts) or "(no matching code was found)"


def verify_citations(text: str, evidence: list[Evidence]) -> tuple[str, list[dict]]:
    """Keep citations that point into the evidence and strip the brackets from all others."""
    citations: list[dict] = []

    def check(match: re.Match[str]) -> str:
        path, start = match.group(1), int(match.group(2))
        end = int(match.group(3) or start)
        source = next(
            (
                e
                for e in evidence
                if e.path == path and start >= e.start_line and end <= e.end_line and start <= end
            ),
            None,
        )
        if source is None:
            return f"{path} (unverified)"
        citation = {
            "path": path,
            "start_line": start,
            "end_line": end,
            "symbol": source.symbol,
            "language": source.language,
        }
        if citation not in citations:
            citations.append(citation)
        return match.group(0)

    return _CITATION.sub(check, text), citations
