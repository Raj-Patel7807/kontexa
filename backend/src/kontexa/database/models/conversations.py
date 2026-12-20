"""Repository chat conversations, messages and project memory."""

import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from kontexa.database.models.base import TimestampMixin, UUIDPrimaryKeyMixin
from kontexa.database.session import Base


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's private chat thread about one repository."""

    __tablename__ = "conversations"
    __table_args__ = (
        Index("idx_conversations_repository_user", "repository_id", "user_id", "updated_at"),
    )

    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)


class Message(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One turn. Assistant turns carry verified citations and the agent's tool steps."""

    __tablename__ = "messages"
    __table_args__ = (Index("idx_messages_conversation", "conversation_id", "created_at"),)

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(10), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(String(10), nullable=False, default="ask")  # ask | agent
    citations: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    steps: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    error: Mapped[str | None] = mapped_column(Text)


class ProjectMemory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A rule or decision about a repository that is added to AI prompts."""

    __tablename__ = "project_memories"
    __table_args__ = (Index("idx_project_memories_repository", "repository_id"),)

    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)  # rule | decision | note
    content: Mapped[str] = mapped_column(Text, nullable=False)
