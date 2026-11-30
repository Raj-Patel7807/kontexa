"""Conversation context window management and history budget truncation."""

import logging
from collections.abc import Sequence

from kontexa.ai.interfaces import LLMMessage
from kontexa.database.models.messages import Message

logger = logging.getLogger(__name__)


class ContextWindowManager:
    """Calculates and trims historical messages to fit model context ceilings safely."""

    def __init__(
        self,
        max_messages: int = 20,
        max_characters: int = 24000,
    ) -> None:
        self.max_messages = max(2, max_messages)
        self.max_characters = max(1000, max_characters)

    def trim_history(
        self,
        prior_messages: Sequence[Message],
        current_prompt: str,
        system_prompt: str | None = None,
    ) -> list[LLMMessage]:
        """Assemble an ordered list of LLMMessage objects within token/character budget.

        Retains the most recent conversational turns while dropping older turns when
        the aggregate character budget is exceeded. Always reserves space for system
        prompt and the current user message.

        Args:
            prior_messages: Chronologically ordered list of prior Message entities.
            current_prompt: Incoming user prompt for this turn.
            system_prompt: Optional rendered system prompt.

        Returns:
            list[LLMMessage]: Truncated, properly formatted LLMMessage list including
                history followed by the current user prompt.
        """
        fixed_chars = len(current_prompt) + (len(system_prompt) if system_prompt else 0)
        available_budget = max(500, self.max_characters - fixed_chars)

        # Truncate by message count first (take last N messages)
        recent_candidates = list(prior_messages[-self.max_messages :])

        accumulated_chars = 0
        selected_messages: list[Message] = []

        # Traverse backwards from most recent to oldest to keep freshest context
        for msg in reversed(recent_candidates):
            content = msg.content or ""
            msg_length = len(content)
            if accumulated_chars + msg_length > available_budget:
                logger.info(
                    "Context window truncated: omitting older message id=%s to stay within budget "
                    "(budget=%d, accumulated=%d)",
                    msg.id,
                    available_budget,
                    accumulated_chars,
                )
                break
            accumulated_chars += msg_length
            selected_messages.append(msg)

        # Restore chronological order
        selected_messages.reverse()

        llm_messages: list[LLMMessage] = []
        for m in selected_messages:
            role_val = m.role.value if hasattr(m.role, "value") else str(m.role)
            llm_messages.append(LLMMessage(role=role_val, content=m.content))

        # Append current user prompt at the end
        llm_messages.append(LLMMessage(role="user", content=current_prompt))

        return llm_messages


def assemble_conversation_context(
    prior_messages: Sequence[Message],
    current_prompt: str,
    system_prompt: str | None = None,
    max_messages: int = 20,
    max_characters: int = 24000,
) -> list[LLMMessage]:
    """Convenience helper to assemble and trim LLM conversational messages."""
    manager = ContextWindowManager(
        max_messages=max_messages,
        max_characters=max_characters,
    )
    return manager.trim_history(
        prior_messages=prior_messages,
        current_prompt=current_prompt,
        system_prompt=system_prompt,
    )
