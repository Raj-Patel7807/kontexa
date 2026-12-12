"""Knowledge domain exceptions for validation, extraction, and ingestion failures."""

from fastapi import status

from kontexa.core.exceptions import KontexaError


class KnowledgeError(KontexaError):
    """Base exception for knowledge errors. All of them are caused by the uploaded content."""

    def __init__(self, message: str, code: str = "KNOWLEDGE_ERROR") -> None:
        super().__init__(message, code=code, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


class FileValidationError(KnowledgeError):
    """Raised when an uploaded document fails size, MIME, or extension validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, code="FILE_VALIDATION_ERROR")


class MalwareScanRejectedError(KnowledgeError):
    """Raised when malware signature or suspicious executable pattern is detected."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, code="MALWARE_SCAN_REJECTED")


class ExtractionError(KnowledgeError):
    """Raised when text extraction or decoding from raw file bytes fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message=message, code="EXTRACTION_FAILED")
