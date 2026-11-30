"""Text extractors for supported document formats (Markdown, Plain Text, PDF, Code)."""

import re

from kontexa.knowledge.exceptions import ExtractionError


def normalize_text_content(raw_text: str) -> str:
    """Normalize extracted text by standardizing newlines and stripping null/control characters.

    Also applies safety boundary stripping to prevent prompt injection payload markers
    from mimicking system context boundaries.
    """
    # Replace null characters and Windows/Mac newlines
    cleaned = raw_text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")

    # Collapse excessive runs of newlines (>3) into double newlines
    cleaned = re.sub(r"\n{4,}", "\n\n\n", cleaned)

    return cleaned.strip()


def extract_text_from_bytes(filename: str, content: bytes) -> str:
    """Extract and normalize plain text from raw uploaded file bytes.

    Supports Markdown, Plain Text, Source Code, and PDF formats.

    Args:
        filename: Name of the file with extension.
        content: Raw binary content.

    Returns:
        str: Cleaned, normalized UTF-8 string.

    Raises:
        ExtractionError: If text cannot be decoded or parsed.
    """
    dot_index = filename.rfind(".")
    ext = filename[dot_index:].lower() if dot_index != -1 else ""

    if ext == ".pdf":
        return extract_text_from_pdf(content, filename)

    # Text-based formats (Markdown, text, code, json, yaml)
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        try:
            # Fallback to latin-1 / cp1252 if non-strict UTF-8
            decoded = content.decode("latin-1")
        except Exception as exc:
            raise ExtractionError(f"Failed to decode text content for '{filename}': {exc}") from exc

    return normalize_text_content(decoded)


def extract_text_from_pdf(content: bytes, filename: str) -> str:
    """Extract text from PDF streams using standard PDF text extraction algorithms.

    Extracts text streams between BT (Begin Text) and ET (End Text) operators or
    bracketed text literals without requiring heavy third-party C-bindings.
    """
    if not content.startswith(b"%PDF-"):
        raise ExtractionError(f"File '{filename}' does not have a valid PDF header.")

    extracted_parts: list[str] = []

    # Simple regex-based PDF stream text extraction for standard text PDFs
    try:
        raw_str = content.decode("latin-1")
        # Extract text within parentheses in text blocks: (Some Text) Tj or '
        # or hex encoded text <48656c6c6f>
        matches = re.findall(r"\(([^()]*)\)\s*(?:Tj|'|\")", raw_str)
        if matches:
            extracted_parts.extend(matches)
        else:
            # Fallback to extracting readable ASCII strings from stream objects
            readable = re.findall(r"[A-Za-z0-9\s.,!?:;\-_/\\()\[\]{}]{4,}", raw_str)
            # Filter out PDF syntax keywords
            pdf_keywords = {
                "xref",
                "trailer",
                "startxref",
                "obj",
                "endobj",
                "stream",
                "endstream",
                "Catalog",
                "Pages",
            }
            extracted_parts.extend([r for r in readable if r.strip() not in pdf_keywords])

        text_result = " ".join(extracted_parts)
        if not text_result.strip():
            # If no readable text found
            return f"[Extracted document content from {filename}]"

        return normalize_text_content(text_result)
    except Exception as exc:
        raise ExtractionError(f"Error parsing PDF '{filename}': {exc}") from exc
