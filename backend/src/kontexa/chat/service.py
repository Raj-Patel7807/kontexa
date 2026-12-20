"""Conversations about a repository, answered from its code."""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kontexa.agent.context import repository_context
from kontexa.agent.explorer import Explorer, Step
from kontexa.agent.tools import RepositoryTools
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.ai.interfaces import LLMMessage, LLMRequest
from kontexa.ai.structured import UNTRUSTED_NOTICE
from kontexa.core.exceptions import KontexaError, ResourceNotFoundError
from kontexa.core.logging import redact_secrets
from kontexa.database.models import Conversation, Message, Repository
from kontexa.retrieval.grounding import render_evidence, verify_citations
from kontexa.retrieval.search import CodeRetriever, Evidence

logger = logging.getLogger(__name__)

HISTORY_MESSAGES = 10
MAX_HISTORY_CHARS = 4000

_SYSTEM = f"""You are the repository assistant in Kontexa, talking to a developer.
Answer from the code excerpts provided. Rules:
- Cite the code behind each claim as [path:start-end], using paths and line numbers exactly as
  they appear in the excerpts. Use no other citation format.
- If the excerpts do not contain the answer, say what is missing instead of guessing.
- Be direct and concrete. Use Markdown, with fenced code blocks that name the language.
- You can only read code here. For code changes, show the change and suggest creating a task.

{UNTRUSTED_NOTICE}"""

ChatEvent = tuple[str, dict[str, Any]]


async def get_conversation(
    db: AsyncSession, repository_id: uuid.UUID, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> Conversation:
    """Load one of the user's own conversations."""
    stmt = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.repository_id == repository_id,
        Conversation.user_id == user_id,
    )
    conversation = (await db.execute(stmt)).scalar_one_or_none()
    if conversation is None:
        raise ResourceNotFoundError("Conversation not found.")
    return conversation


class ChatService:
    """Streams one answer. It opens its own sessions because it outlives the request handler."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], gateway: AIGateway) -> None:
        self.sessions = sessions
        self.gateway = gateway

    async def stream(
        self,
        repository_id: uuid.UUID,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        question: str,
        mode: str,
    ) -> AsyncIterator[ChatEvent]:
        """Yield status, step, delta, done and error events; store both messages."""
        async with self.sessions() as db:
            repo = await db.get_one(Repository, repository_id)
            conversation = await db.get_one(Conversation, conversation_id)
            history = await self._history(db, conversation_id)
            now = datetime.now(UTC)
            conversation.updated_at = now
            db.add(
                Message(
                    conversation_id=conversation_id,
                    role="user",
                    content=question,
                    mode=mode,
                    created_at=now,
                )
            )
            await db.commit()

            answer, evidence, steps = "", [], []
            error: str | None = None
            try:
                async for kind, data in self._answer(db, repo, user_id, question, mode, history):
                    if kind == "evidence":
                        evidence = data["items"]
                        continue
                    if kind == "step":
                        steps.append(data)
                    elif kind == "delta":
                        answer += data["text"]
                    yield kind, data
            except KontexaError as exc:
                error = getattr(exc, "safe_message", exc.message)
            except Exception as exc:
                logger.error("Chat failed: %s", redact_secrets(repr(exc)))
                error = "Something went wrong while answering. Try again."
            finally:
                # Shielded and in its own session: a partial answer is kept if the reader leaves.
                content, citations = verify_citations(answer, evidence)
                message = Message(
                    id=uuid.uuid4(),
                    conversation_id=conversation_id,
                    role="assistant",
                    content=content,
                    mode=mode,
                    citations=citations,
                    steps=steps,
                    error=error,
                )
                message_id = str(message.id)
                await asyncio.shield(asyncio.create_task(self._save(message)))
            await db.commit()  # usage records
            if error:
                yield "error", {"message": error, "message_id": message_id}
            else:
                yield (
                    "done",
                    {"message_id": message_id, "content": content, "citations": citations},
                )

    async def _save(self, message: Message) -> None:
        async with self.sessions() as db:
            db.add(message)
            await db.commit()

    async def _answer(
        self,
        db: AsyncSession,
        repo: Repository,
        user_id: uuid.UUID,
        question: str,
        mode: str,
        history: list[Message],
    ) -> AsyncIterator[ChatEvent]:
        usage = UsageContext(db, repo.workspace_id, user_id, "chat")
        context = await repository_context(db, repo)
        evidence: list[Evidence]
        if mode == "agent":
            tools = RepositoryTools(db, self.gateway, repo, user_id)
            explorer = Explorer(self.gateway, tools, usage)
            yield "status", {"text": "Exploring the repository"}
            previous = "\n".join(f"{m.role}: {m.content[:500]}" for m in history[-4:])
            goal = f"Answer: {question}\n\nEarlier messages:\n{previous or 'none'}"
            step: Step
            async for step in explorer.run(goal, context):
                yield "step", dict(step)
            evidence, material = tools.evidence, explorer.transcript
        else:
            yield "status", {"text": "Searching the code"}
            result = await CodeRetriever(db, self.gateway).search(
                repo, _search_query(question, history), user_id=user_id
            )
            evidence, material = result.evidence, render_evidence(result.evidence)
            if result.degraded:
                yield "status", {"text": "Semantic search is unavailable; using keywords only"}
        yield "evidence", {"items": evidence}
        yield "status", {"text": "Writing the answer"}

        messages = [
            LLMMessage(role=m.role, content=m.content[:MAX_HISTORY_CHARS])
            for m in history
            if m.content
        ]
        prompt = f"{context}\n\nCode excerpts:\n{material}\n\nQuestion: {question}"
        messages.append(LLMMessage(role="user", content=prompt))
        request = LLMRequest(messages=messages, system_prompt=_SYSTEM, max_tokens=4096)
        async for chunk in self.gateway.stream_chat(request, usage):
            if chunk.delta:
                yield "delta", {"text": chunk.delta}

    async def _history(self, db: AsyncSession, conversation_id: uuid.UUID) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.error.is_(None))
            .order_by(Message.created_at.desc())
            .limit(HISTORY_MESSAGES)
        )
        return list(reversed((await db.execute(stmt)).scalars().all()))


def _search_query(question: str, history: list[Message]) -> str:
    """Short follow-ups such as 'and where is it called?' need the previous question."""
    previous = next((m.content for m in reversed(history) if m.role == "user"), None)
    return f"{previous}\n{question}" if previous and len(question.split()) < 8 else question
