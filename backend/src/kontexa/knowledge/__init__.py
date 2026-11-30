"""Knowledge domain package: ingestion, chunking, extraction, and document management."""

from kontexa.knowledge.chunker import SlidingWindowChunker, TextChunk
from kontexa.knowledge.exceptions import (
    ExtractionError,
    FileValidationError,
    KnowledgeError,
    MalwareScanRejectedError,
)
from kontexa.knowledge.extractors import extract_text_from_bytes, normalize_text_content
from kontexa.knowledge.storage import BaseStorageAdapter, LocalStorageAdapter
from kontexa.knowledge.validators import compute_sha256, validate_file_upload

__all__ = [
    "BaseStorageAdapter",
    "ExtractionError",
    "FileValidationError",
    "KnowledgeError",
    "LocalStorageAdapter",
    "MalwareScanRejectedError",
    "SlidingWindowChunker",
    "TextChunk",
    "compute_sha256",
    "extract_text_from_bytes",
    "normalize_text_content",
    "validate_file_upload",
]
