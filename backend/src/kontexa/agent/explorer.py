"""A bounded loop in which a model gathers information with read-only tools."""

from collections.abc import AsyncIterator
from typing import TypedDict

from kontexa.agent.tools import TOOL_GUIDE, AgentAction, RepositoryTools
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.ai.structured import fence, generate_structured

MAX_TRANSCRIPT_CHARS = 120_000

_SYSTEM = f"""You investigate a code repository step by step to prepare the goal below.
Choose one tool call at a time. Prefer reading the relevant code over guessing. Never repeat a
call. Call finish as soon as you know enough.

{TOOL_GUIDE}"""


class Step(TypedDict):
    """A tool call as shown to users."""

    tool: str
    target: str
    reason: str


class Explorer:
    """Collects a transcript of tool calls; the caller turns it into an answer."""

    def __init__(
        self, gateway: AIGateway, tools: RepositoryTools, usage: UsageContext, max_steps: int = 8
    ) -> None:
        self.gateway = gateway
        self.tools = tools
        self.usage = usage
        self.max_steps = max_steps
        self._observations: list[str] = []

    @property
    def transcript(self) -> str:
        """Everything observed, dropping the oldest observations if it grows too long."""
        kept: list[str] = []
        size = 0
        for observation in reversed(self._observations):
            size += len(observation)
            if kept and size > MAX_TRANSCRIPT_CHARS:
                break
            kept.append(observation)
        return "\n\n".join(reversed(kept)) or "(nothing was inspected)"

    async def run(self, goal: str, context: str) -> AsyncIterator[Step]:
        """Explore until the model finishes or the step limit is reached."""
        seen: set[str] = set()
        for number in range(1, self.max_steps + 1):
            prompt = (
                f"Goal:\n{goal}\n\nRepository:\n{context}\n\nObservations so far:\n"
                f"{self.transcript}\n\nThis is step {number} of at most {self.max_steps}."
            )
            action = await generate_structured(
                self.gateway,
                system=_SYSTEM,
                prompt=prompt,
                schema=AgentAction,
                usage=self.usage,
                max_tokens=1024,
            )
            signature = action.model_dump_json(exclude={"reason"})
            if action.tool == "finish" or signature in seen:
                return
            seen.add(signature)
            target = action.path or action.query
            yield Step(tool=action.tool, target=target, reason=action.reason)
            observation = await self.tools.run(action)
            self._observations.append(
                f"Step {number}: {action.tool}({target})\n{fence(action.tool, observation)}"
            )
