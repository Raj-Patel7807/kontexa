"""Format Server-Sent Events."""

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi.responses import StreamingResponse


def sse_message(event: str, data: dict[str, Any], event_id: int | None = None) -> str:
    """One event; json.dumps never emits raw newlines, so a single data line is enough."""
    prefix = f"id: {event_id}\n" if event_id is not None else ""
    return f"{prefix}event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def sse_response(stream: AsyncIterator[str]) -> StreamingResponse:
    """A response that proxies must not buffer."""
    headers = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream, media_type="text/event-stream", headers=headers)
