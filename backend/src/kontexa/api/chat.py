"""Repository chat: private conversations and streamed answers."""

import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from kontexa.api.deps import Csrf, Gateway, RepositoryMember
from kontexa.api.sse import sse_message, sse_response
from kontexa.chat.service import ChatService, get_conversation
from kontexa.core.exceptions import ConflictError
from kontexa.database.models import Conversation, Message
from kontexa.database.session import AsyncSessionLocal

router = APIRouter(prefix="/workspaces/{workspace_id}/repositories/{repository_id}", tags=["Chat"])


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    mode: Literal["ask", "agent"]
    citations: list[dict]
    steps: list[dict]
    error: str | None
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class ChatRequest(BaseModel):
    """A question. Without a conversation id a new conversation is started."""

    message: str = Field(min_length=1, max_length=8000)
    mode: Literal["ask", "agent"] = "ask"
    conversation_id: uuid.UUID | None = None


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(ctx: RepositoryMember) -> list[Conversation]:
    """The user's own conversations, most recent first."""
    stmt = (
        select(Conversation)
        .where(Conversation.repository_id == ctx.repository.id, Conversation.user_id == ctx.user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(100)
    )
    return [*(await ctx.db.execute(stmt)).scalars()]


@router.get("/conversations/{conversation_id}")
async def read_conversation(
    ctx: RepositoryMember, conversation_id: uuid.UUID
) -> ConversationDetail:
    """A conversation with its messages."""
    conversation = await get_conversation(ctx.db, ctx.repository.id, ctx.user.id, conversation_id)
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation.id)
        .order_by(Message.created_at)
    )
    messages = (await ctx.db.execute(stmt)).scalars()
    return ConversationDetail(
        **ConversationOut.model_validate(conversation).model_dump(),
        messages=[MessageOut.model_validate(m) for m in messages],
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Csrf],
)
async def delete_conversation(ctx: RepositoryMember, conversation_id: uuid.UUID) -> None:
    """Delete a conversation."""
    await ctx.db.delete(
        await get_conversation(ctx.db, ctx.repository.id, ctx.user.id, conversation_id)
    )


@router.post("/chat", dependencies=[Csrf])
async def chat(payload: ChatRequest, ctx: RepositoryMember, gateway: Gateway) -> StreamingResponse:
    """Answer a question as an event stream: meta, status, step, delta, then done or error."""
    if ctx.repository.indexed_commit is None:
        raise ConflictError("Wait until the repository has been indexed.")
    if payload.conversation_id:
        conversation = await get_conversation(
            ctx.db, ctx.repository.id, ctx.user.id, payload.conversation_id
        )
    else:
        conversation = Conversation(
            id=uuid.uuid4(),
            repository_id=ctx.repository.id,
            user_id=ctx.user.id,
            title=" ".join(payload.message.split())[:120],
        )
        ctx.db.add(conversation)
        await ctx.db.commit()
    answer = ChatService(AsyncSessionLocal, gateway).stream(
        ctx.repository.id, ctx.user.id, conversation.id, payload.message, payload.mode
    )

    async def events() -> AsyncIterator[str]:
        yield sse_message("meta", {"conversation_id": conversation.id, "title": conversation.title})
        async for kind, data in answer:
            yield sse_message(kind, data)

    return sse_response(events())
