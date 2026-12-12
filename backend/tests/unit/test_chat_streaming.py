"""Tests for Sprint 12 — Streaming chat, SSE events, and context window management."""

import uuid
from datetime import UTC, datetime

import pytest

from kontexa.ai.exceptions import AIRateLimitError
from kontexa.ai.gateway import AIGateway
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.chat.context import ContextWindowManager
from kontexa.chat.events import (
    SSEEvent,
    format_citation_event,
    format_done_event,
    format_error_event,
    format_token_event,
    format_usage_event,
)
from kontexa.core.config import Settings
from kontexa.database.models.conversations import Conversation
from kontexa.database.models.messages import Message
from kontexa.database.models.workspaces import Workspace, WorkspaceMember
from kontexa.schemas.conversations import MessageCreateRequest, MessageRole
from kontexa.services.conversations import ConversationService
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

# ---------------------------------------------------------------------------
# Unit tests for SSE event formatting
# ---------------------------------------------------------------------------


def test_sse_event_encoding() -> None:
    """Verify SSE event encodes per the standard W3C text/event-stream specification."""
    event = SSEEvent(event="token", data='{"delta": "hello"}', id="1", retry=1000)
    raw = event.encode()
    assert "id: 1\n" in raw
    assert "event: token\n" in raw
    assert "retry: 1000\n" in raw
    assert 'data: {"delta": "hello"}\n\n' in raw


def test_sse_format_helpers() -> None:
    """Verify token, citation, usage, error, and done formatting helpers."""
    token_str = format_token_event("To optimize queries,")
    assert "event: token" in token_str
    assert '"delta": "To optimize queries,"' in token_str

    cit_str = format_citation_event("c1", "code", "backend/main.py", [10, 20], "abc1234")
    assert "event: citation" in cit_str
    assert '"path": "backend/main.py"' in cit_str
    assert '"commit": "abc1234"' in cit_str

    usage_str = format_usage_event(100, 50, 150, "gpt-4o-mini", 0.00015)
    assert "event: usage" in usage_str
    assert '"total_tokens": 150' in usage_str
    assert '"cost_usd": 0.00015' in usage_str

    err_str = format_error_event("RATE_LIMIT", "Provider rate limit reached")
    assert "event: error" in err_str
    assert '"code": "RATE_LIMIT"' in err_str

    done_str = format_done_event()
    assert "event: done" in done_str
    assert "data: [DONE]" in done_str


# ---------------------------------------------------------------------------
# Unit tests for Context Window Manager
# ---------------------------------------------------------------------------


def test_context_window_manager_truncation_by_count() -> None:
    """Verify oldest messages are dropped when count exceeds max_messages."""
    conv_id = uuid.uuid4()
    messages = [
        Message(id=uuid.uuid4(), conversation_id=conv_id, role="user", content=f"Msg {i}")
        for i in range(10)
    ]

    manager = ContextWindowManager(max_messages=4, max_characters=10000)
    history = manager.trim_history(
        prior_messages=messages,
        current_prompt="Latest user prompt",
    )

    # Should retain 4 historical messages + 1 current prompt = 5 items
    assert len(history) == 5
    assert history[-1].role == "user"
    assert history[-1].content == "Latest user prompt"
    assert history[0].content == "Msg 6"
    assert history[3].content == "Msg 9"


def test_context_window_manager_truncation_by_character_budget() -> None:
    """Verify messages exceeding aggregate character limit are trimmed from oldest first."""
    conv_id = uuid.uuid4()
    msg1 = Message(id=uuid.uuid4(), conversation_id=conv_id, role="user", content="A" * 500)
    msg2 = Message(id=uuid.uuid4(), conversation_id=conv_id, role="assistant", content="B" * 500)
    msg3 = Message(id=uuid.uuid4(), conversation_id=conv_id, role="user", content="C" * 200)

    # Total prior = 1200 chars. Set character budget to 800 chars (excluding current prompt)
    manager = ContextWindowManager(max_messages=10, max_characters=900)
    history = manager.trim_history(
        prior_messages=[msg1, msg2, msg3],
        current_prompt="Prompt of 50 chars" + "X" * 32,
    )

    # msg1 should be omitted due to exceeding the character budget
    contents = [m.content for m in history]
    assert "A" * 500 not in contents
    assert "C" * 200 in contents


# ---------------------------------------------------------------------------
# Streaming Chat Service Tests with Mock Provider
# ---------------------------------------------------------------------------


class MockChatSession:
    """Session supporting message collection and execution during streaming tests."""

    def __init__(self) -> None:
        self.workspaces: dict[uuid.UUID, Workspace] = {}
        self.workspace_members: list[WorkspaceMember] = []
        self.conversations: dict[uuid.UUID, Conversation] = {}
        self.messages: dict[uuid.UUID, Message] = {}
        self.ai_providers: list[object] = []
        self.ai_models: list[object] = []
        self.ai_usage: list[object] = []

    def add(self, instance: object) -> None:
        now = datetime.now(UTC)
        if isinstance(instance, Workspace):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.workspaces[instance.id] = instance
        elif isinstance(instance, Message):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.created_at = getattr(instance, "created_at", None) or now
            self.messages[instance.id] = instance
        elif isinstance(instance, Conversation):
            if not getattr(instance, "id", None):
                instance.id = uuid.uuid4()
            instance.deleted_at = None
            self.conversations[instance.id] = instance

    async def flush(self) -> None:
        pass

    async def commit(self) -> None:
        pass

    async def refresh(self, instance: object) -> None:
        pass

    async def execute(self, stmt: object) -> object:
        compiled = stmt.compile()  # type: ignore[attr-defined]
        stmt_str = str(compiled)
        params = compiled.params

        class Result:
            def __init__(self, data: list[object]) -> None:
                self._data = data

            def scalars(self) -> object:
                return self

            def all(self) -> list[object]:
                return self._data

            def scalar_one_or_none(self) -> object | None:
                return self._data[0] if self._data else None

        if "FROM workspaces" in stmt_str:
            ws_id = params.get("id_1") or params.get("id")
            for ws in self.workspaces.values():
                if str(ws.id) == str(ws_id):
                    return Result([ws])
            return Result([])

        if "FROM workspace_members" in stmt_str and "count" in stmt_str.lower():
            return Result([1])

        if "FROM workspace_members" in stmt_str and "workspace_members.role" in stmt_str:
            return Result([WorkspaceRole.MEMBER])

        if "FROM conversations" in stmt_str:
            conv_id = params.get("id_1") or params.get("id")
            for c in self.conversations.values():
                if str(c.id) == str(conv_id):
                    return Result([c])
            return Result([])

        if "FROM messages" in stmt_str:
            conv_msgs = list(self.messages.values())
            return Result(conv_msgs)

        return Result([])


@pytest.mark.asyncio
async def test_stream_message_tokens_and_persistence() -> None:
    """Verify stream_message yields tokens, usage, and done frames and persists messages."""
    settings = Settings(
        app_env="development",
        database_url="postgresql+asyncpg://mock:mock@localhost:5432/mock",
        session_cookie_secret="test_secret_for_sessions_minimum_32_chars!",
        csrf_secret="test_csrf_secret_minimum_32_characters_long!",
        ai_default_provider="mock",
    )
    mock_provider = MockAIProvider()
    mock_provider.set_canned_stream_chunks(["Hello", " ", "World", "!"])

    ai_gateway = AIGateway(settings=settings)
    ai_gateway.register_provider("mock", mock_provider)

    session = MockChatSession()
    ws_id = uuid.uuid4()
    user_id = uuid.uuid4()
    conv_id = uuid.uuid4()

    ws = Workspace(id=ws_id, name="Test WS")
    session.add(ws)

    conv = Conversation(
        id=conv_id,
        workspace_id=ws_id,
        title="New Conversation",
    )
    session.add(conv)

    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    conv_service = ConversationService(
        db=session,  # type: ignore[arg-type]
        ws_service=ws_service,
        ai_gateway=ai_gateway,
    )

    req = MessageCreateRequest(content="Tell me hello")
    events: list[str] = []

    async for chunk in conv_service.stream_message(
        workspace_id=ws_id,
        conversation_id=conv_id,
        user_id=user_id,
        payload=req,
    ):
        events.append(chunk)

    full_stream = "".join(events)

    # 1. Verify token deltas were emitted
    assert "event: token" in full_stream
    assert '"delta": "Hello"' in full_stream
    assert '"delta": "World"' in full_stream

    # 2. Verify usage frame was emitted
    assert "event: usage" in full_stream
    assert '"completion_tokens":' in full_stream

    # 3. Verify terminal done signal
    assert "event: done\ndata: [DONE]" in full_stream

    # 4. Verify user and assistant messages were persisted in database
    persisted = list(session.messages.values())
    assert len(persisted) == 2
    user_saved = [m for m in persisted if m.role == MessageRole.USER][0]
    assistant_saved = [m for m in persisted if m.role == MessageRole.ASSISTANT][0]

    assert user_saved.content == "Tell me hello"
    assert assistant_saved.content == "Hello World!"
    assert assistant_saved.metadata_["streamed"] is True


@pytest.mark.asyncio
async def test_stream_message_error_handling_safe_message() -> None:
    """Verify provider errors are emitted safely via event: error without raw credential leaks."""
    settings = Settings(
        app_env="development",
        database_url="postgresql+asyncpg://mock:mock@localhost:5432/mock",
        session_cookie_secret="test_secret_for_sessions_minimum_32_chars!",
        csrf_secret="test_csrf_secret_minimum_32_characters_long!",
        ai_default_provider="mock",
    )
    mock_provider = MockAIProvider()
    mock_provider.simulate_error(
        AIRateLimitError(
            message="Rate limit 429: sensitive_token_sk_live_12345 quota exceeded",
            provider="mock",
        )
    )

    ai_gateway = AIGateway(settings=settings)
    ai_gateway.register_provider("mock", mock_provider)

    session = MockChatSession()
    ws_id = uuid.uuid4()
    user_id = uuid.uuid4()
    conv_id = uuid.uuid4()

    ws = Workspace(id=ws_id, name="Test WS")
    session.add(ws)

    conv = Conversation(
        id=conv_id,
        workspace_id=ws_id,
        title="Streaming Error Test",
    )
    session.add(conv)

    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    conv_service = ConversationService(
        db=session,  # type: ignore[arg-type]
        ws_service=ws_service,
        ai_gateway=ai_gateway,
    )

    events: list[str] = []
    async for chunk in conv_service.stream_message(
        workspace_id=ws_id,
        conversation_id=conv_id,
        user_id=user_id,
        payload=MessageCreateRequest(content="Cause error"),
    ):
        events.append(chunk)

    full_stream = "".join(events)

    # Verify safe error event was emitted
    assert "event: error" in full_stream
    assert "sensitive_token_sk_live_12345" not in full_stream
    assert "AI provider request limit reached" in full_stream

    # Verify terminal done signal followed
    assert "event: done\ndata: [DONE]" in full_stream


@pytest.mark.asyncio
async def test_stream_message_reconnect_idempotency() -> None:
    """Verify duplicate idempotency key yields cached content without duplicate messages."""
    settings = Settings(
        app_env="development",
        database_url="postgresql+asyncpg://mock:mock@localhost:5432/mock",
        session_cookie_secret="test_secret_for_sessions_minimum_32_chars!",
        csrf_secret="test_csrf_secret_minimum_32_characters_long!",
        ai_default_provider="mock",
    )
    mock_provider = MockAIProvider()
    mock_provider.set_canned_stream_chunks(["Idempotent", " ", "response"])

    ai_gateway = AIGateway(settings=settings)
    ai_gateway.register_provider("mock", mock_provider)

    session = MockChatSession()
    ws_id = uuid.uuid4()
    user_id = uuid.uuid4()
    conv_id = uuid.uuid4()

    ws = Workspace(id=ws_id, name="Test WS")
    session.add(ws)

    conv = Conversation(
        id=conv_id,
        workspace_id=ws_id,
        title="Idempotency Stream Test",
    )
    session.add(conv)

    ws_service = WorkspaceService(db=session)  # type: ignore[arg-type]
    conv_service = ConversationService(
        db=session,  # type: ignore[arg-type]
        ws_service=ws_service,
        ai_gateway=ai_gateway,
    )

    req = MessageCreateRequest(
        content="Idempotent streaming request",
        idempotency_key="stream_key_abc_999",
    )

    # First stream invocation
    events_1: list[str] = []
    async for chunk in conv_service.stream_message(
        workspace_id=ws_id,
        conversation_id=conv_id,
        user_id=user_id,
        payload=req,
    ):
        events_1.append(chunk)

    # Reconnect / retry with same idempotency key
    events_2: list[str] = []
    async for chunk in conv_service.stream_message(
        workspace_id=ws_id,
        conversation_id=conv_id,
        user_id=user_id,
        payload=req,
    ):
        events_2.append(chunk)

    # Messages in database should not be duplicated
    persisted_user_msgs = [
        m
        for m in session.messages.values()
        if m.role == MessageRole.USER
        and m.metadata_
        and m.metadata_.get("idempotency_key") == "stream_key_abc_999"
    ]
    assert len(persisted_user_msgs) == 1

    # Second response should have yielded the cached content and completed
    full_stream_2 = "".join(events_2)
    assert "event: token" in full_stream_2
    assert "event: done\ndata: [DONE]" in full_stream_2


def test_stream_denial_is_a_status_code_not_a_broken_stream() -> None:
    """Access is checked before StreamingResponse commits to 200."""
    from fastapi.testclient import TestClient

    from kontexa.api.deps import get_conversation_service, get_current_user, require_csrf
    from kontexa.core.exceptions import PermissionDeniedError
    from kontexa.database.models.users import User
    from kontexa.main import create_app

    started: list[bool] = []

    class DeniedService:
        async def authorize_stream(self, **_: object) -> None:
            raise PermissionDeniedError("Requires member role.")

        async def stream_message(self, **_: object):  # type: ignore[no-untyped-def]
            started.append(True)
            yield format_done_event()

    app = create_app(Settings(app_env="test"))
    app.dependency_overrides[get_current_user] = lambda: User(
        id=uuid.uuid4(), email="v@example.com", name="Viewer"
    )
    app.dependency_overrides[require_csrf] = lambda: None
    app.dependency_overrides[get_conversation_service] = DeniedService

    response = TestClient(app).post(
        f"/api/v1/workspaces/{uuid.uuid4()}/conversations/{uuid.uuid4()}/messages/stream",
        json={"content": "hi"},
    )

    assert response.status_code == 403
    assert response.json()["code"] == "PERMISSION_DENIED"
    assert started == []


@pytest.mark.asyncio
async def test_client_disconnect_keeps_prompt_and_drops_partial_reply() -> None:
    """Closing the stream mid-reply (client gone) stops generation without saving a half answer."""
    settings = Settings(app_env="development", ai_default_provider="mock")
    provider = MockAIProvider()
    provider.set_canned_stream_chunks(["one", " two", " three"])
    gateway = AIGateway(settings=settings)
    gateway.register_provider("mock", provider)

    session = MockChatSession()
    ws_id, conv_id = uuid.uuid4(), uuid.uuid4()
    session.add(Workspace(id=ws_id, name="WS"))
    session.add(Conversation(id=conv_id, workspace_id=ws_id, title="t"))
    service = ConversationService(
        db=session,  # type: ignore[arg-type]
        ws_service=WorkspaceService(db=session),  # type: ignore[arg-type]
        ai_gateway=gateway,
    )

    stream = service.stream_message(
        workspace_id=ws_id,
        conversation_id=conv_id,
        user_id=uuid.uuid4(),
        payload=MessageCreateRequest(content="count"),
    )
    async for frame in stream:
        if frame.startswith("event: token"):
            break
    await stream.aclose()  # what Starlette does when the client disconnects

    roles = [m.role for m in session.messages.values()]
    assert roles == [MessageRole.USER]
