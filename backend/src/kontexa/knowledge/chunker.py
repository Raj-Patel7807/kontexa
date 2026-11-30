"""Sliding window text chunker conforming to Sprint 13 and Architecture specifications."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    """Represents a text chunk produced by the sliding window chunker.

    Attributes:
        chunk_index: Zero-indexed position of chunk within the document version.
        content: Text content of this chunk.
        start_char: Starting character offset in the original document text.
        end_char: Ending character offset in the original document text.
        token_count_approx: Approximate token count of the chunk.
    """

    chunk_index: int
    content: str
    start_char: int
    end_char: int
    token_count_approx: int


class SlidingWindowChunker:
    """Splits normalized text into overlapping chunks using sliding windows.

    Conforms to [docs/ARCHITECTURE.md § 5.5]:
    - Default window size: ~500 tokens (approx. 2000 characters).
    - Default overlap: ~50 tokens (approx. 200 characters).
    - Preserves chunk indexes, start/end character offsets, and semantic paragraphs.
    """

    def __init__(
        self,
        target_tokens: int = 500,
        overlap_tokens: int = 50,
        chars_per_token: float = 4.0,
    ) -> None:
        self.target_tokens = max(50, target_tokens)
        self.overlap_tokens = min(overlap_tokens, target_tokens // 2)
        self.chunk_size_chars = int(self.target_tokens * chars_per_token)
        self.overlap_chars = int(self.overlap_tokens * chars_per_token)
        self.step_size = max(100, self.chunk_size_chars - self.overlap_chars)

    def chunk_text(self, text: str) -> list[TextChunk]:
        """Split text into an ordered list of TextChunk objects.

        Splits respect natural paragraph and sentence boundaries whenever feasible.

        Args:
            text: Normalized document string.

        Returns:
            list[TextChunk]: Ordered list of chunk objects.
        """
        if not text or not text.strip():
            return []

        chunks: list[TextChunk] = []
        total_len = len(text)
        start = 0
        chunk_idx = 0

        while start < total_len:
            end = min(start + self.chunk_size_chars, total_len)

            # If not at the very end of text, attempt to break on newline or sentence end
            if end < total_len:
                # Look backwards for newline
                newline_pos = text.rfind("\n", start + self.overlap_chars, end)
                if newline_pos != -1:
                    end = newline_pos + 1
                else:
                    # Look backwards for period / sentence terminator
                    period_pos = text.rfind(". ", start + self.overlap_chars, end)
                    if period_pos != -1:
                        end = period_pos + 2

            chunk_content = text[start:end].strip()
            if chunk_content:
                approx_tokens = max(1, len(chunk_content.split()))
                chunks.append(
                    TextChunk(
                        chunk_index=chunk_idx,
                        content=chunk_content,
                        start_char=start,
                        end_char=end,
                        token_count_approx=approx_tokens,
                    )
                )
                chunk_idx += 1

            if end >= total_len:
                break

            # Slide window forward by step_size
            next_start = end - self.overlap_chars
            if next_start <= start:
                next_start = start + self.step_size
            start = next_start

        return chunks
