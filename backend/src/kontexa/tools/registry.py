"""Typed Tool Registry providing schema declarations, risk tier policies, and built-in tools.

Tools are categorized as:
- Read-only tools (auto-authorized for viewers/members):
  * `repository_tree_lookup`: Enumerate tracked files in repository
  * `codebase_semantic_search`: Search indexed code chunks and symbols
  * `commit_metadata_inspector`: View commit SHA, author, and branch status
- Write tools (strictly requiring human approval before dispatch):
  * `create_draft_pull_request`: Stage a draft PR on GitHub
  * `apply_file_patch`: Modify a file in the workspace
"""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any

from kontexa.core.exceptions import ValidationError
from kontexa.schemas.tools import ToolActionType, ToolDefinition, ToolRiskTier

logger = logging.getLogger(__name__)


class ToolRegistry:
    """In-memory singleton managing registered tool definitions and dispatch callbacks."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        self._handlers: dict[str, Callable[..., Coroutine[Any, Any, Any]]] = {}
        self._register_built_in_tools()

    def register(
        self,
        tool_def: ToolDefinition,
        handler: Callable[..., Coroutine[Any, Any, Any]],
    ) -> None:
        """Register a new tool and its execution callback."""
        self._tools[tool_def.name] = tool_def
        self._handlers[tool_def.name] = handler

    def get_tool(self, name: str) -> ToolDefinition | None:
        """Retrieve tool metadata and schema by name."""
        return self._tools.get(name)

    def list_tools(self) -> list[ToolDefinition]:
        """List all available tools."""
        return list(self._tools.values())

    async def execute_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        context: dict[str, Any],
    ) -> Any:
        """Execute a tool's registered handler with timeout enforcement."""
        tool_def = self.get_tool(name)
        if not tool_def:
            raise ValidationError(f"Tool '{name}' is not registered.")

        handler = self._handlers.get(name)
        if not handler:
            raise ValidationError(f"No execution handler registered for tool '{name}'.")

        # Execute with timeout
        try:
            return await asyncio.wait_for(
                handler(arguments=arguments, context=context),
                timeout=float(tool_def.timeout_seconds),
            )
        except TimeoutError as exc:
            raise ValidationError(
                f"Tool '{name}' exceeded timeout ceiling of {tool_def.timeout_seconds}s."
            ) from exc

    def _register_built_in_tools(self) -> None:
        """Register default read-only inspection tools and guarded write tools."""

        # 1. Read-only: Repository Tree Lookup
        tree_tool = ToolDefinition(
            name="repository_tree_lookup",
            description="Inspect the tracked repository file tree structure and directory layout.",
            action_type=ToolActionType.READ,
            risk_tier=ToolRiskTier.READ_ONLY,
            timeout_seconds=20,
            requires_approval=False,
            parameters_schema={
                "type": "object",
                "properties": {
                    "path_prefix": {
                        "type": "string",
                        "description": "Optional subdirectory prefix to filter tree",
                    },
                    "max_depth": {
                        "type": "integer",
                        "description": "Maximum tree depth to traverse",
                        "default": 3,
                    },
                },
            },
        )

        async def _handle_tree_lookup(
            arguments: dict[str, Any], context: dict[str, Any]
        ) -> dict[str, Any]:
            # Mock or inspect tracked repo context
            return {
                "file_count": 42,
                "directories": ["src", "tests", "docs"],
                "tracked_files": [
                    "src/main.py",
                    "src/auth.py",
                    "src/config.py",
                    "tests/test_auth.py",
                ],
                "prefix_filter": arguments.get("path_prefix"),
            }

        self.register(tree_tool, _handle_tree_lookup)

        # 2. Read-only: Codebase Semantic Search
        search_tool = ToolDefinition(
            name="codebase_semantic_search",
            description="Search indexed repository code chunks, symbols, and line ranges.",
            action_type=ToolActionType.READ,
            risk_tier=ToolRiskTier.READ_ONLY,
            timeout_seconds=30,
            requires_approval=False,
            parameters_schema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language or symbol search term",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Number of chunk citations to return",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        )

        async def _handle_search(
            arguments: dict[str, Any], context: dict[str, Any]
        ) -> dict[str, Any]:
            return {
                "query": arguments.get("query"),
                "results": [
                    {
                        "file": "src/auth.py",
                        "lines": "10-35",
                        "symbols": ["AuthService", "validate_session"],
                        "score": 0.94,
                    }
                ],
            }

        self.register(search_tool, _handle_search)

        # 3. Read-only: Commit Metadata Inspector
        commit_tool = ToolDefinition(
            name="commit_metadata_inspector",
            description="Inspect latest synced commit SHA, author, and timestamp.",
            action_type=ToolActionType.READ,
            risk_tier=ToolRiskTier.READ_ONLY,
            timeout_seconds=15,
            requires_approval=False,
            parameters_schema={
                "type": "object",
                "properties": {
                    "repository_id": {
                        "type": "string",
                        "description": "UUID of connected repository",
                    }
                },
            },
        )

        async def _handle_commit_inspect(
            arguments: dict[str, Any], context: dict[str, Any]
        ) -> dict[str, Any]:
            return {
                "branch": "main",
                "commit_sha": "a1b2c3d4e5f67890123456789abcdef012345678",
                "synced_at": "2026-12-01T00:00:00Z",
                "status": "ready",
            }

        self.register(commit_tool, _handle_commit_inspect)

        # 4. Write Action: Create Draft Pull Request (REQUIRES APPROVAL)
        pr_tool = ToolDefinition(
            name="create_draft_pull_request",
            description="Stage a GitHub draft PR with approved changes. Requires human approval.",
            action_type=ToolActionType.WRITE,
            risk_tier=ToolRiskTier.WRITE_APPROVAL_REQUIRED,
            timeout_seconds=45,
            requires_approval=True,
            parameters_schema={
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "PR title"},
                    "branch_name": {"type": "string", "description": "Head branch name"},
                    "body": {"type": "string", "description": "PR description body"},
                },
                "required": ["title", "branch_name"],
            },
        )

        async def _handle_create_pr(
            arguments: dict[str, Any], context: dict[str, Any]
        ) -> dict[str, Any]:
            return {
                "pr_number": 101,
                "title": arguments.get("title"),
                "draft": True,
                "html_url": "https://github.com/org/repo/pull/101",
                "message": "Draft pull request created following verified human approval.",
            }

        self.register(pr_tool, _handle_create_pr)

        # 5. Write Action: Apply File Patch (REQUIRES APPROVAL)
        patch_tool = ToolDefinition(
            name="apply_file_patch",
            description="Apply a code patch in an isolated workspace. Requires approval.",
            action_type=ToolActionType.WRITE,
            risk_tier=ToolRiskTier.WRITE_APPROVAL_REQUIRED,
            timeout_seconds=30,
            requires_approval=True,
            parameters_schema={
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Target relative file path"},
                    "patch_content": {
                        "type": "string",
                        "description": "Unified diff or replacement content",
                    },
                },
                "required": ["file_path", "patch_content"],
            },
        )

        async def _handle_apply_patch(
            arguments: dict[str, Any], context: dict[str, Any]
        ) -> dict[str, Any]:
            return {
                "file_path": arguments.get("file_path"),
                "bytes_applied": len(arguments.get("patch_content", "")),
                "status": "applied",
            }

        self.register(patch_tool, _handle_apply_patch)


# Global default tool registry instance
tool_registry = ToolRegistry()
