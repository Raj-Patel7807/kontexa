"""File validation and security scanning for uploaded documents."""

import hashlib
import logging

from kontexa.knowledge.exceptions import FileValidationError, MalwareScanRejectedError

logger = logging.getLogger(__name__)

# Supported MIME types and extensions
ALLOWED_EXTENSIONS: set[str] = {
    ".md",
    ".markdown",
    ".txt",
    ".pdf",
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".json",
    ".yaml",
    ".yml",
    ".csv",
}

# Known executable magic byte headers to reject immediately
BLOCKED_MAGIC_SIGNATURES: list[bytes] = [
    b"MZ",  # Windows PE binary (.exe, .dll)
    b"\x7fELF",  # Linux ELF executable
    b"\xca\xfe\xba\xbe",  # Mach-O universal binary
    b"\xfe\xed\xfa\xce",  # Mach-O binary
    b"\xfe\xed\xfa\xcf",  # Mach-O 64-bit binary
]

# Standard maximum upload ceiling: 25 MB
DEFAULT_MAX_FILE_BYTES: int = 25 * 1024 * 1024


def compute_sha256(content: bytes) -> str:
    """Compute standard SHA-256 hex digest of raw binary bytes."""
    return hashlib.sha256(content).hexdigest()


def validate_file_upload(
    filename: str,
    content: bytes,
    max_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> None:
    """Perform security and format checks on uploaded document bytes.

    Args:
        filename: Original file name provided by the client.
        content: Raw binary payload.
        max_bytes: Upper ceiling on file payload size.

    Raises:
        FileValidationError: If file is empty, exceeds size, or has unsupported extension.
        MalwareScanRejectedError: If suspicious executable magic signature is detected.
    """
    if not content:
        raise FileValidationError("Uploaded file is empty (0 bytes).")

    if len(content) > max_bytes:
        size_mb = round(len(content) / (1024 * 1024), 2)
        max_mb = round(max_bytes / (1024 * 1024), 2)
        raise FileValidationError(
            f"File size ({size_mb} MB) exceeds maximum allowed limit ({max_mb} MB)."
        )

    # Check extension
    dot_index = filename.rfind(".")
    if dot_index == -1:
        raise FileValidationError(f"File '{filename}' lacks a valid file extension.")

    ext = filename[dot_index:].lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed_list = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise FileValidationError(
            f"Unsupported file extension '{ext}'. Allowed extensions: {allowed_list}"
        )

    # Malware and executable signature verification point
    scan_for_malware_signatures(content, filename)


def scan_for_malware_signatures(content: bytes, filename: str) -> None:
    """Inspect magic header bytes for executable binaries and malware heuristics.

    This function serves as an integration point for external scanning engines
    (such as ClamAV or VirusTotal in enterprise environments).
    """
    prefix = content[:8]
    for signature in BLOCKED_MAGIC_SIGNATURES:
        if prefix.startswith(signature):
            logger.warning(
                "Malware security gate rejected upload '%s': matched blocked signature %r",
                filename,
                signature,
            )
            raise MalwareScanRejectedError(
                f"File '{filename}' failed security screening: disallowed executable binary format."
            )
