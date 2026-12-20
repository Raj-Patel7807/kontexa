"""Detect and redact credentials in repository content."""

import re
from dataclasses import dataclass

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*-----")),
    (
        "GitHub token",
        re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    ),
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("OpenAI API key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{32,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{20,}\b")),
    ("Stripe key", re.compile(r"\b[rs]k_live_[A-Za-z0-9]{20,}\b")),
    ("npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
]


@dataclass(frozen=True)
class SecretMatch:
    """A credential found in text. The value itself is never stored."""

    kind: str
    line: int


def find_secrets(text: str) -> list[SecretMatch]:
    """Locate strings whose format identifies them as real credentials."""
    return sorted(
        (
            SecretMatch(kind, text.count("\n", 0, match.start()) + 1)
            for kind, pattern in _PATTERNS
            for match in pattern.finditer(text)
        ),
        key=lambda m: m.line,
    )


def redact_credentials(text: str) -> str:
    """Replace credentials but keep every line break, so line numbers stay valid."""
    for _, pattern in _PATTERNS:
        text = pattern.sub(lambda m: "[REDACTED]" + "\n" * m.group(0).count("\n"), text)
    return text
