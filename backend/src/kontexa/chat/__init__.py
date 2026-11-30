"""Chat domain package for conversation orchestration, SSE streaming, and context assembly."""

from kontexa.chat.context import ContextWindowManager, assemble_conversation_context
from kontexa.chat.events import (
    SSEEvent,
    format_citation_event,
    format_done_event,
    format_error_event,
    format_token_event,
    format_usage_event,
)

__all__ = [
    "ContextWindowManager",
    "SSEEvent",
    "assemble_conversation_context",
    "format_citation_event",
    "format_done_event",
    "format_error_event",
    "format_token_event",
    "format_usage_event",
]
