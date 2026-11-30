"""Server-Sent Events (SSE) formatting utilities and event specifications."""

import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SSEEvent:
    """Represents a Server-Sent Event frame.

    Attributes:
        event: SSE event type name (e.g., 'token', 'citation', 'usage', 'error', 'done').
        data: Serialized data string or JSON payload.
        id: Optional event ID for reconnect tracking.
        retry: Optional reconnection wait interval in milliseconds.
    """

    event: str
    data: str
    id: str | None = None
    retry: int | None = None

    def encode(self) -> str:
        """Format event into strict SSE wire protocol lines."""
        lines: list[str] = []
        if self.id is not None:
            lines.append(f"id: {self.id}")
        if self.event:
            lines.append(f"event: {self.event}")
        if self.retry is not None:
            lines.append(f"retry: {self.retry}")

        # Support multi-line data payloads if present
        for line in self.data.splitlines():
            lines.append(f"data: {line}")
        if not self.data:
            lines.append("data: ")

        return "\n".join(lines) + "\n\n"


def format_token_event(delta: str) -> str:
    """Format incremental text token delta event."""
    return SSEEvent(
        event="token",
        data=json.dumps({"delta": delta}, ensure_ascii=False),
    ).encode()


def format_citation_event(
    citation_id: str,
    citation_type: str,
    path: str,
    lines: list[int] | tuple[int, int],
    commit: str | None = None,
) -> str:
    """Format verifiable citation grounding event."""
    payload: dict[str, Any] = {
        "id": citation_id,
        "type": citation_type,
        "path": path,
        "lines": list(lines),
    }
    if commit:
        payload["commit"] = commit

    return SSEEvent(
        event="citation",
        data=json.dumps(payload, ensure_ascii=False),
    ).encode()


def format_usage_event(
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    model: str,
    cost_usd: float,
) -> str:
    """Format token accounting and cost event."""
    payload = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "model": model,
        "cost_usd": cost_usd,
    }
    return SSEEvent(
        event="usage",
        data=json.dumps(payload, ensure_ascii=False),
    ).encode()


def format_error_event(code: str, message: str) -> str:
    """Format safe error event prior to stream termination."""
    payload = {
        "code": code,
        "message": message,
    }
    return SSEEvent(
        event="error",
        data=json.dumps(payload, ensure_ascii=False),
    ).encode()


def format_done_event() -> str:
    """Format terminal stream event signal."""
    return SSEEvent(
        event="done",
        data="[DONE]",
    ).encode()
