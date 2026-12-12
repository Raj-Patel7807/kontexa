"""Domain service for managing conversations, message persistence, and chat interactions."""

import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.exceptions import AIProviderError
from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import LLMRequest, TokenUsage
from kontexa.ai.models import calculate_token_cost
from kontexa.chat.context import assemble_conversation_context
from kontexa.chat.events import (
    format_done_event,
    format_error_event,
    format_token_event,
    format_usage_event,
)
from kontexa.core.exceptions import ResourceNotFoundError
from kontexa.database.models.conversations import Conversation
from kontexa.database.models.messages import Message
from kontexa.database.models.projects import Project
from kontexa.schemas.conversations import (
    ConversationCreateRequest,
    ConversationUpdateRequest,
    MessageCreateRequest,
    MessageRole,
)
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)


def generate_title_from_content(content: str) -> str:
    """Derive a clean conversation title from the first message content."""
    clean_text = " ".join(content.strip().split())
    if len(clean_text) <= 50:
        return clean_text
    return clean_text[:47].rstrip() + "..."


class ConversationService:
    """Service encapsulating conversation and message persistence with workspace scoping."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        ai_gateway: AIGateway | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.ai_gateway = ai_gateway or AIGateway()

    async def list_conversations(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        project_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Conversation]:
        """List active conversations for a workspace, optionally filtered by project."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )

        query = (
            select(Conversation)
            .where(
                Conversation.workspace_id == workspace_id,
                Conversation.deleted_at.is_(None),
            )
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
            .offset(offset)
        )

        if project_id:
            query = query.where(Conversation.project_id == project_id)

        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def get_conversation(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Conversation:
        """Fetch conversation, enforcing workspace scoping and membership."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )

        query = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
            Conversation.deleted_at.is_(None),
        )
        result = await self.db.execute(query)
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise ResourceNotFoundError(
                f"Conversation {conversation_id} not found in workspace {workspace_id}."
            )
        return conversation

    async def create_conversation(
        self,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: ConversationCreateRequest,
    ) -> Conversation:
        """Initialize a new conversation thread within the workspace."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        # If project_id is provided, verify it belongs to this workspace
        if payload.project_id:
            prj_query = select(Project.id).where(
                Project.id == payload.project_id,
                Project.workspace_id == workspace_id,
                Project.deleted_at.is_(None),
            )
            prj_res = await self.db.execute(prj_query)
            if not prj_res.scalar_one_or_none():
                raise ResourceNotFoundError(
                    f"Project {payload.project_id} not found in workspace {workspace_id}."
                )

        conversation = Conversation(
            workspace_id=workspace_id,
            project_id=payload.project_id,
            title=payload.title or "New Conversation",
            is_active=True,
        )
        self.db.add(conversation)
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def update_conversation(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: ConversationUpdateRequest,
    ) -> Conversation:
        """Rename an existing conversation."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        conversation = await self.get_conversation(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        conversation.title = payload.title
        conversation.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def delete_conversation(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Soft delete a conversation thread."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        conversation = await self.get_conversation(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )
        conversation.deleted_at = datetime.now(UTC)
        await self.db.commit()

    async def list_messages(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Message]:
        """Fetch all messages for a conversation in chronological order."""
        # Validates membership & conversation workspace scoping
        await self.get_conversation(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        query = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def send_message(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: MessageCreateRequest,
    ) -> tuple[Message, Message]:
        """Post a user message, perform title derivation, and generate a dev response."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        conversation = await self.get_conversation(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        # Idempotency check: if client provided an idempotency key, check if already recorded
        metadata: dict[str, Any] = {}
        if payload.idempotency_key:
            metadata["idempotency_key"] = payload.idempotency_key
            # Check for existing message with matching idempotency key in this conversation
            existing_query = select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == MessageRole.USER,
            )
            existing_res = await self.db.execute(existing_query)
            for msg in existing_res.scalars().all():
                if (
                    msg.metadata_
                    and msg.metadata_.get("idempotency_key") == payload.idempotency_key
                ):
                    # Return existing user message and subsequent assistant response
                    assist_query = (
                        select(Message)
                        .where(
                            Message.conversation_id == conversation_id,
                            Message.role == MessageRole.ASSISTANT,
                            Message.created_at >= msg.created_at,
                        )
                        .order_by(Message.created_at.asc())
                        .limit(1)
                    )
                    assist_res = await self.db.execute(assist_query)
                    assist_msg = assist_res.scalar_one_or_none()
                    if assist_msg:
                        return msg, assist_msg

        # Persist user message
        user_msg = Message(
            conversation_id=conversation_id,
            user_id=user_id,
            role=MessageRole.USER,
            content=payload.content,
            metadata_=metadata if metadata else None,
        )
        self.db.add(user_msg)

        # Update title if still generic "New Conversation"
        if not conversation.title or conversation.title == "New Conversation":
            conversation.title = generate_title_from_content(payload.content)

        conversation.updated_at = datetime.now(UTC)

        # Resolve workspace and optional project metadata for prompt rendering
        workspace_name = "Workspace"
        project_name: str | None = None
        try:
            workspace = await self.ws_service.get_workspace(
                workspace_id=workspace_id, user_id=user_id
            )
            workspace_name = (
                workspace["name"]
                if isinstance(workspace, dict)
                else getattr(workspace, "name", "Workspace")
            )
            if conversation.project_id:
                project = await self.ws_service.get_project(
                    workspace_id=workspace_id,
                    project_id=conversation.project_id,
                    user_id=user_id,
                )
                project_name = project.name
        except Exception:
            pass

        # Render system prompt via versioned prompt template
        try:
            system_prompt = self.ai_gateway.render_prompt(
                "system_chat",
                version="v1",
                workspace_name=workspace_name,
                project_name=project_name or "General Workspace",
            )
        except Exception:
            system_prompt = (
                f"You are Kontexa, an intelligent AI software engineering assistant operating "
                f"inside workspace '{workspace_name}'."
            )

        # Assemble conversational turn history using context window limits
        history_query = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.id != user_msg.id,
            )
            .order_by(Message.created_at.desc())
            .limit(self.ai_gateway.settings.ai_context_window_max_messages)
        )
        history_res = await self.db.execute(history_query)
        prior_messages = list(reversed(history_res.scalars().all()))

        llm_messages = assemble_conversation_context(
            prior_messages=prior_messages,
            current_prompt=payload.content,
            system_prompt=system_prompt,
            max_messages=self.ai_gateway.settings.ai_context_window_max_messages,
            max_characters=self.ai_gateway.settings.ai_context_window_max_chars,
        )

        llm_request = LLMRequest(
            messages=llm_messages,
            system_prompt=system_prompt,
        )

        # Dispatch generation through AI Gateway with usage recording and error safety
        try:
            ai_response = await self.ai_gateway.generate_chat(
                request=llm_request,
                workspace_id=workspace_id,
                user_id=user_id,
                db=self.db,
            )
            assistant_content = ai_response.content
            assistant_metadata: dict[str, Any] = {
                "model": ai_response.model,
                "provider": ai_response.provider,
                "prompt_tokens": ai_response.usage.prompt_tokens,
                "completion_tokens": ai_response.usage.completion_tokens,
                "total_tokens": ai_response.usage.total_tokens,
                "cost_usd": ai_response.usage.cost_usd,
                "latency_ms": ai_response.latency_ms,
            }
        except AIProviderError as exc:
            logger.warning(
                "AI provider error in conversation %s: %s", conversation_id, exc.internal_message
            )
            assistant_content = (
                f"**[AI Service Notice]** Unable to generate a response at this time. "
                f"{exc.safe_message}"
            )
            assistant_metadata = {
                "error": True,
                "error_code": exc.code,
                "provider": exc.provider,
            }
        except Exception as exc:
            logger.error(
                "Unexpected failure during AI response generation in conversation %s: %s",
                conversation_id,
                exc,
            )
            assistant_content = (
                "**[AI Service Notice]** An unexpected system error occurred while generating "
                "a response. Please retry shortly."
            )
            assistant_metadata = {"error": True, "error_code": "SYSTEM_ERROR"}

        assistant_msg = Message(
            conversation_id=conversation_id,
            user_id=None,
            role=MessageRole.ASSISTANT,
            content=assistant_content,
            metadata_=assistant_metadata,
        )
        self.db.add(assistant_msg)

        await self.db.commit()
        await self.db.refresh(user_msg)
        await self.db.refresh(assistant_msg)

        return user_msg, assistant_msg

    async def authorize_stream(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Run the stream's access checks before any response bytes are sent.

        A StreamingResponse commits to 200 before its generator runs, so denial raised inside
        the generator would surface as a broken stream instead of 403/404.
        """
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )
        await self.get_conversation(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )

    async def stream_message(
        self,
        workspace_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: MessageCreateRequest,
    ) -> AsyncIterator[str]:
        """Stream assistant response deltas as Server-Sent Events (SSE).

        Yields SSE formatted frames (token, usage, error, done) while persisting the
        user message and the accumulated final assistant message into the database.
        Includes cancellation handling, idempotency deduplication, and context management.

        Args:
            workspace_id: ID of the workspace tenancy.
            conversation_id: ID of the active conversation thread.
            user_id: ID of the requesting user.
            payload: Message creation request containing user prompt and optional idempotency key.

        Yields:
            str: SSE encoded strings ready for transmission over HTTP.
        """
        # 1. Authorize workspace membership
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.MEMBER,
        )

        # 2. Verify conversation exists and belongs to workspace
        conversation = await self.get_conversation(
            workspace_id=workspace_id,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        metadata: dict[str, Any] = {}
        if payload.idempotency_key:
            metadata["idempotency_key"] = payload.idempotency_key
            # Check for existing message with matching idempotency key in this conversation
            existing_query = select(Message).where(
                Message.conversation_id == conversation_id,
                Message.role == MessageRole.USER,
            )
            existing_res = await self.db.execute(existing_query)
            for msg in existing_res.scalars().all():
                if (
                    msg.metadata_
                    and msg.metadata_.get("idempotency_key") == payload.idempotency_key
                ):
                    # Found duplicate request: fetch persisted assistant response and stream once
                    assist_query = (
                        select(Message)
                        .where(
                            Message.conversation_id == conversation_id,
                            Message.role == MessageRole.ASSISTANT,
                            Message.created_at >= msg.created_at,
                        )
                        .order_by(Message.created_at.asc())
                        .limit(1)
                    )
                    assist_res = await self.db.execute(assist_query)
                    assist_msg = assist_res.scalar_one_or_none()
                    if assist_msg:
                        yield format_token_event(assist_msg.content)
                        yield format_done_event()
                        return

        # 3. Persist user message
        user_msg = Message(
            conversation_id=conversation_id,
            user_id=user_id,
            role=MessageRole.USER,
            content=payload.content,
            metadata_=metadata if metadata else None,
        )
        self.db.add(user_msg)

        if not conversation.title or conversation.title == "New Conversation":
            conversation.title = generate_title_from_content(payload.content)

        conversation.updated_at = datetime.now(UTC)
        await self.db.commit()
        await self.db.refresh(user_msg)

        # 4. Resolve workspace and project metadata for prompt rendering
        workspace_name = "Workspace"
        project_name: str | None = None
        try:
            workspace = await self.ws_service.get_workspace(
                workspace_id=workspace_id, user_id=user_id
            )
            workspace_name = (
                workspace["name"]
                if isinstance(workspace, dict)
                else getattr(workspace, "name", "Workspace")
            )
            if conversation.project_id:
                project = await self.ws_service.get_project(
                    workspace_id=workspace_id,
                    project_id=conversation.project_id,
                    user_id=user_id,
                )
                project_name = project.name
        except Exception:
            pass

        try:
            system_prompt = self.ai_gateway.render_prompt(
                "system_chat",
                version="v1",
                workspace_name=workspace_name,
                project_name=project_name or "General Workspace",
            )
        except Exception:
            system_prompt = (
                f"You are Kontexa, an intelligent AI software engineering assistant operating "
                f"inside workspace '{workspace_name}'."
            )

        # 5. Assemble context window
        history_query = (
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.id != user_msg.id,
            )
            .order_by(Message.created_at.desc())
            .limit(self.ai_gateway.settings.ai_context_window_max_messages)
        )
        history_res = await self.db.execute(history_query)
        prior_messages = list(reversed(history_res.scalars().all()))

        llm_messages = assemble_conversation_context(
            prior_messages=prior_messages,
            current_prompt=payload.content,
            system_prompt=system_prompt,
            max_messages=self.ai_gateway.settings.ai_context_window_max_messages,
            max_characters=self.ai_gateway.settings.ai_context_window_max_chars,
        )

        llm_request = LLMRequest(
            messages=llm_messages,
            system_prompt=system_prompt,
        )

        # 6. Stream tokens and track completion
        accumulated_chunks: list[str] = []
        model_used: str = self.ai_gateway.settings.ai_default_chat_model
        provider_used: str = self.ai_gateway.settings.ai_default_provider
        is_error = False

        try:
            async for chunk in self.ai_gateway.stream_chat(
                request=llm_request,
                workspace_id=workspace_id,
                user_id=user_id,
                db=self.db,
            ):
                if chunk.model:
                    model_used = chunk.model
                if chunk.delta:
                    accumulated_chunks.append(chunk.delta)
                    yield format_token_event(chunk.delta)

        except AIProviderError as exc:
            is_error = True
            logger.warning(
                "AI Provider error during streaming in conversation %s: %s",
                conversation_id,
                exc.internal_message,
            )
            yield format_error_event(code=exc.code, message=exc.safe_message)
            if not accumulated_chunks:
                accumulated_chunks.append(
                    f"**[AI Service Notice]** Unable to complete response. {exc.safe_message}"
                )
        except Exception as exc:
            is_error = True
            logger.error(
                "Unexpected failure during streaming in conversation %s: %s",
                conversation_id,
                exc,
            )
            yield format_error_event(
                code="SYSTEM_ERROR",
                message="An unexpected system error occurred while generating the response.",
            )
            if not accumulated_chunks:
                accumulated_chunks.append(
                    "**[AI Service Notice]** An unexpected system error occurred while generating "
                    "a response. Please retry shortly."
                )

        full_content = "".join(accumulated_chunks)

        # Calculate approximate usage and cost
        prompt_tokens = sum(len(m.content.split()) for m in llm_messages) + (
            len(system_prompt.split()) if system_prompt else 0
        )
        completion_tokens = len(full_content.split())
        total_tokens = prompt_tokens + completion_tokens
        cost_usd, cost_cents = calculate_token_cost(model_used, prompt_tokens, completion_tokens)

        # Emit usage event if not failed before tokens
        if not is_error or completion_tokens > 0:
            yield format_usage_event(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                model=model_used,
                cost_usd=cost_usd,
            )

        # 7. Persist accumulated assistant message
        assistant_metadata: dict[str, Any] = {
            "model": model_used,
            "provider": provider_used,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "cost_usd": cost_usd,
            "streamed": True,
        }
        if is_error:
            assistant_metadata["error"] = True

        assistant_msg = Message(
            conversation_id=conversation_id,
            user_id=None,
            role=MessageRole.ASSISTANT,
            content=full_content,
            metadata_=assistant_metadata,
        )
        self.db.add(assistant_msg)

        # Record AI usage in database
        usage_record = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_usd,
            cost_cents=cost_cents,
        )
        await self.ai_gateway.record_usage(
            db=self.db,
            workspace_id=workspace_id,
            user_id=user_id,
            model_name=model_used,
            provider_name=provider_used,
            usage=usage_record,
        )

        await self.db.commit()

        # Emit terminal done signal
        yield format_done_event()
