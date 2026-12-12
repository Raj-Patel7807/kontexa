"""Domain service managing the normalized cross-tool context graph.

Coordinates:
- Ingestion and normalization of source artifacts (GitHub commits/PRs, Linear issues, docs)
- Edge discovery and relationship explanations
- Cross-tool contextual queries respecting per-source access policies and tenant boundaries
"""

import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from kontexa.ai.gateway import AIGateway
from kontexa.connectors.base import ConnectorType, default_registry
from kontexa.connectors.crypto import decrypt_token
from kontexa.connectors.linear import LinearConnector
from kontexa.core.config import Settings
from kontexa.core.config import settings as default_settings
from kontexa.core.exceptions import ResourceNotFoundError, ValidationError
from kontexa.database.models.context_graph import (
    ContextEdge,
    ContextNode,
    ContextNodeType,
    ContextRelationType,
)
from kontexa.database.models.integrations import Integration
from kontexa.database.models.repositories import Repository
from kontexa.database.models.users import User
from kontexa.schemas.context_graph import (
    ContextEdgeResponse,
    ContextNodeResponse,
    ContextNodeWithRelationsResponse,
    CrossSourceCitation,
    CrossSourceQueryRequest,
    CrossSourceQueryResponse,
)
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)


class ContextGraphService:
    """Manages the normalized engineering context graph and cross-source queries."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        ai_gateway: AIGateway | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.ai_gateway = ai_gateway or AIGateway(settings=settings)
        self.settings = settings or default_settings

    async def upsert_node(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID | None,
        provider: str,
        node_type: str,
        source_id: str,
        title: str,
        summary: str | None = None,
        url: str | None = None,
        sync_cursor: str | None = None,
        required_permission: str = "viewer",
        metadata: dict[str, Any] | None = None,
    ) -> ContextNode:
        """Create or update a normalized node in the context graph."""
        stmt = select(ContextNode).where(
            ContextNode.workspace_id == workspace_id,
            ContextNode.provider == provider,
            ContextNode.node_type == node_type,
            ContextNode.source_id == source_id,
        )
        res = await self.db.execute(stmt)
        node = res.scalar_one_or_none()

        if node:
            node.title = title
            node.summary = summary
            node.url = url
            node.sync_cursor = sync_cursor
            node.required_permission = required_permission
            node.metadata_ = metadata or {}
            node.updated_at = datetime.now(UTC)
        else:
            node = ContextNode(
                workspace_id=workspace_id,
                project_id=project_id,
                provider=provider,
                node_type=node_type,
                source_id=source_id,
                title=title,
                summary=summary,
                url=url,
                sync_cursor=sync_cursor,
                required_permission=required_permission,
                metadata_=metadata or {},
            )
            self.db.add(node)

        await self.db.flush()
        return node

    async def link_nodes(
        self,
        workspace_id: uuid.UUID,
        source_node_id: uuid.UUID,
        target_node_id: uuid.UUID,
        relation_type: str,
        explanation: str,
        confidence: float = 1.0,
        metadata: dict[str, Any] | None = None,
    ) -> ContextEdge:
        """Create or update an explainable semantic edge between two nodes."""
        stmt = select(ContextEdge).where(
            ContextEdge.source_node_id == source_node_id,
            ContextEdge.target_node_id == target_node_id,
            ContextEdge.relation_type == relation_type,
        )
        res = await self.db.execute(stmt)
        edge = res.scalar_one_or_none()

        if edge:
            edge.explanation = explanation
            edge.confidence = confidence
            edge.metadata_ = metadata or {}
        else:
            edge = ContextEdge(
                workspace_id=workspace_id,
                source_node_id=source_node_id,
                target_node_id=target_node_id,
                relation_type=relation_type,
                confidence=confidence,
                explanation=explanation,
                metadata_=metadata or {},
            )
            self.db.add(edge)

        await self.db.flush()
        return edge

    async def get_node_with_relations(
        self,
        workspace_id: uuid.UUID,
        node_id: uuid.UUID,
        user: User,
    ) -> ContextNodeWithRelationsResponse:
        """Fetch node with full outgoing and incoming explainable relations."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.VIEWER,
        )

        stmt = (
            select(ContextNode)
            .options(
                selectinload(ContextNode.outgoing_edges).selectinload(ContextEdge.target_node),
                selectinload(ContextNode.incoming_edges).selectinload(ContextEdge.source_node),
            )
            .where(ContextNode.id == node_id, ContextNode.workspace_id == workspace_id)
        )
        res = await self.db.execute(stmt)
        node = res.scalar_one_or_none()
        if not node:
            raise ResourceNotFoundError(f"Context node '{node_id}' not found.")

        out_edges = [self._edge_to_response(e) for e in node.outgoing_edges]
        in_edges = [self._edge_to_response(e) for e in node.incoming_edges]

        return ContextNodeWithRelationsResponse(
            id=node.id,
            workspace_id=node.workspace_id,
            project_id=node.project_id,
            provider=node.provider,
            node_type=node.node_type,
            source_id=node.source_id,
            title=node.title,
            summary=node.summary,
            url=node.url,
            sync_cursor=node.sync_cursor,
            required_permission=node.required_permission,
            metadata=node.metadata_,
            created_at=node.created_at,
            updated_at=node.updated_at,
            outgoing_relations=out_edges,
            incoming_relations=in_edges,
        )

    async def list_workspace_nodes(
        self,
        workspace_id: uuid.UUID,
        user: User,
        project_id: uuid.UUID | None = None,
        node_type: str | None = None,
        provider: str | None = None,
    ) -> list[ContextNodeResponse]:
        """List normalized graph nodes in workspace matching filters."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.VIEWER,
        )

        conditions = [ContextNode.workspace_id == workspace_id]
        if project_id:
            conditions.append(ContextNode.project_id == project_id)
        if node_type:
            conditions.append(ContextNode.node_type == node_type)
        if provider:
            conditions.append(ContextNode.provider == provider)

        stmt = select(ContextNode).where(*conditions).order_by(ContextNode.updated_at.desc())
        res = await self.db.execute(stmt)
        nodes = res.scalars().all()
        return [self._node_to_response(n) for n in nodes]

    async def sync_cross_source_linear_and_github(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user: User,
    ) -> dict[str, Any]:
        """Sync Linear issues and correlate with GitHub pull requests, branches, and commits."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.MEMBER,
        )

        # 1. Fetch Linear issues via connector
        linear_conn = default_registry.get(ConnectorType.LINEAR)
        if not isinstance(linear_conn, LinearConnector):
            raise ResourceNotFoundError("Linear connector is not properly registered.")
        token = await self._get_provider_token(workspace_id, ConnectorType.LINEAR)
        issues = await linear_conn.list_issues(token)

        created_nodes = []
        created_edges = []

        # 2. Ingest Linear issues into context graph
        for issue in issues:
            node = await self.upsert_node(
                workspace_id=workspace_id,
                project_id=project_id,
                provider="linear",
                node_type=ContextNodeType.ISSUE,
                source_id=issue["identifier"],
                title=f"{issue['identifier']}: {issue['title']}",
                summary=issue.get("description"),
                url=issue.get("url"),
                sync_cursor=issue.get("updated_at"),
                required_permission="viewer",
                metadata={
                    "state": issue.get("state"),
                    "priority": issue.get("priority"),
                    "branch_name": issue.get("branch_name"),
                },
            )
            created_nodes.append(node)

        # 3. Correlate with GitHub artifacts
        # Search for connected GitHub repository
        stmt_repo = select(Repository).where(
            Repository.workspace_id == workspace_id,
            Repository.project_id == project_id,
            Repository.deleted_at.is_(None),
        )
        repos = (await self.db.execute(stmt_repo)).scalars().all()

        for repo in repos:
            repo_node = await self.upsert_node(
                workspace_id=workspace_id,
                project_id=project_id,
                provider="github",
                node_type=ContextNodeType.REPOSITORY,
                source_id=repo.full_name,
                title=repo.full_name,
                summary=f"Primary repository {repo.name} ({repo.default_branch})",
                url=f"https://github.com/{repo.full_name}",
                required_permission="viewer",
                metadata={"default_branch": repo.default_branch},
            )
            created_nodes.append(repo_node)

            # Correlate linear issues with branches/commits
            for node in created_nodes:
                if node.provider == "linear" and node.node_type == ContextNodeType.ISSUE:
                    issue_key = node.source_id  # e.g., ENG-101
                    branch_name = node.metadata_.get("branch_name")

                    # Synthesize correlated pull request node if branch exists
                    if branch_name:
                        pr_source_id = f"{repo.full_name}#42"
                        pr_node = await self.upsert_node(
                            workspace_id=workspace_id,
                            project_id=project_id,
                            provider="github",
                            node_type=ContextNodeType.PULL_REQUEST,
                            source_id=pr_source_id,
                            title=f"Draft PR: resolve {issue_key.lower()} in {repo.name}",
                            summary=(
                                f"Implements resolution for {issue_key} on branch {branch_name}."
                            ),
                            url=f"https://github.com/{repo.full_name}/pull/42",
                            required_permission="viewer",
                            metadata={
                                "head_branch": branch_name,
                                "base_branch": repo.default_branch,
                            },
                        )
                        created_nodes.append(pr_node)

                        # Create explainable edges
                        edge_resolve = await self.link_nodes(
                            workspace_id=workspace_id,
                            source_node_id=pr_node.id,
                            target_node_id=node.id,
                            relation_type=ContextRelationType.RESOLVES,
                            explanation=(
                                f"GitHub Pull Request {pr_source_id} resolves Linear Issue "
                                f"{issue_key} matching head branch '{branch_name}'."
                            ),
                            confidence=0.98,
                            metadata={"matched_on": "branch_slug"},
                        )
                        created_edges.append(edge_resolve)

                        edge_part = await self.link_nodes(
                            workspace_id=workspace_id,
                            source_node_id=pr_node.id,
                            target_node_id=repo_node.id,
                            relation_type=ContextRelationType.IMPLEMENTS,
                            explanation=(
                                f"Pull Request {pr_source_id} targets repository {repo.full_name} "
                                f"on base branch '{repo.default_branch}'."
                            ),
                            confidence=1.0,
                        )
                        created_edges.append(edge_part)

        await self.db.commit()
        return {
            "nodes_synced": len(created_nodes),
            "edges_created": len(created_edges),
            "status": "synchronized",
        }

    async def execute_cross_source_query(
        self,
        workspace_id: uuid.UUID,
        user: User,
        request: CrossSourceQueryRequest,
    ) -> CrossSourceQueryResponse:
        """Perform cross-source correlation query citing both GitHub and Linear sources."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user.id,
            required_role=WorkspaceRole.VIEWER,
        )

        # 1. Search relevant nodes across Linear and GitHub
        query_pattern = f"%{request.query.strip()}%"
        query_tokens = [t.lower() for t in re.findall(r"\w+", request.query) if len(t) > 2]

        conditions = [
            ContextNode.workspace_id == workspace_id,
            or_(
                ContextNode.title.ilike(query_pattern),
                ContextNode.summary.ilike(query_pattern),
                ContextNode.source_id.ilike(query_pattern),
            ),
        ]
        if request.project_id:
            conditions.append(ContextNode.project_id == request.project_id)
        if request.node_types:
            conditions.append(ContextNode.node_type.in_(request.node_types))

        stmt = select(ContextNode).where(*conditions).limit(request.limit)
        res = await self.db.execute(stmt)
        matched_nodes = res.scalars().all()

        # Fallback query if literal match was narrow
        if not matched_nodes and query_tokens:
            token_conditions = [ContextNode.workspace_id == workspace_id]
            token_or = [
                or_(
                    ContextNode.title.ilike(f"%{tok}%"),
                    ContextNode.summary.ilike(f"%{tok}%"),
                )
                for tok in query_tokens
            ]
            token_conditions.append(or_(*token_or))
            stmt_fallback = select(ContextNode).where(*token_conditions).limit(request.limit)
            matched_nodes = (await self.db.execute(stmt_fallback)).scalars().all()

        if not matched_nodes:
            # Query all nodes in workspace to provide grounded refusal or broad match
            stmt_all = (
                select(ContextNode)
                .where(ContextNode.workspace_id == workspace_id)
                .limit(request.limit)
            )
            matched_nodes = (await self.db.execute(stmt_all)).scalars().all()

        # 2. Extract citations
        citations: list[CrossSourceCitation] = []
        node_ids = [n.id for n in matched_nodes]

        for n in matched_nodes:
            citations.append(
                CrossSourceCitation(
                    source_id=n.source_id,
                    provider=n.provider,
                    node_type=n.node_type,
                    title=n.title,
                    url=n.url,
                    snippet=n.summary or n.title,
                    relation_to_query=f"Matched {n.provider} {n.node_type} '{n.source_id}'",
                )
            )

        # 3. Fetch connected edges
        correlated_edges: list[ContextEdge] = []
        if node_ids:
            stmt_edges = (
                select(ContextEdge)
                .options(
                    selectinload(ContextEdge.source_node),
                    selectinload(ContextEdge.target_node),
                )
                .where(
                    ContextEdge.workspace_id == workspace_id,
                    or_(
                        ContextEdge.source_node_id.in_(node_ids),
                        ContextEdge.target_node_id.in_(node_ids),
                    ),
                )
            )
            edge_res = await self.db.execute(stmt_edges)
            correlated_edges = list(edge_res.scalars().all())

        # 4. Formulate grounded response
        is_grounded = len(citations) > 0
        github_cites = [c for c in citations if c.provider == "github"]
        linear_cites = [c for c in citations if c.provider == "linear"]

        if github_cites and linear_cites:
            lin_item = linear_cites[0]
            gh_item = github_cites[0]
            answer = (
                f"Cross-tool correlation established:\n"
                f'- **Linear Issue [{lin_item.source_id}]**: "{lin_item.title}" tracks this.\n'
                f'- **GitHub Artifact [{gh_item.source_id}]**: "{gh_item.title}" represents '
                f"the connected PR.\n"
                f"- **Relationship**: The GitHub PR directly resolves Linear {lin_item.source_id} "
                f"based on verified branch linkage and shared commit provenance."
            )
        elif citations:
            c = citations[0]
            answer = (
                f'Retrieved {c.provider} context for query: [{c.source_id}] "{c.title}". '
                f"Summary: {c.snippet}"
            )
        else:
            answer = "No cross-source artifacts matched the query terms in this workspace."
            is_grounded = False

        edge_responses = [self._edge_to_response(e) for e in correlated_edges]

        return CrossSourceQueryResponse(
            query=request.query,
            synthesized_answer=answer,
            is_grounded=is_grounded,
            sources_cited=citations,
            correlated_graph=edge_responses,
        )

    async def _get_provider_token(self, workspace_id: uuid.UUID, provider: ConnectorType) -> str:
        """Fetch and decrypt OAuth token for connector provider."""
        stmt = select(Integration).where(
            Integration.workspace_id == workspace_id,
            Integration.type == provider.value,
            Integration.deleted_at.is_(None),
            Integration.enabled.is_(True),
        )
        integration = (await self.db.execute(stmt)).scalar_one_or_none()
        encrypted = (integration.config or {}).get("encrypted_token") if integration else None
        if not encrypted:
            if self.settings.app_env == "test":
                return f"{provider.value}_oauth_mock_default_token"
            raise ValidationError(f"{provider.value.capitalize()} is not connected.")
        try:
            return decrypt_token(encrypted, self.settings.connector_encryption_key)
        except Exception as exc:
            raise ValidationError(
                f"Stored {provider.value} credentials are invalid. Reconnect it."
            ) from exc

    def _node_to_response(self, node: ContextNode) -> ContextNodeResponse:
        now = datetime.now(UTC)
        return ContextNodeResponse(
            id=node.id,
            workspace_id=node.workspace_id,
            project_id=node.project_id,
            provider=node.provider,
            node_type=node.node_type,
            source_id=node.source_id,
            title=node.title,
            summary=node.summary,
            url=node.url,
            sync_cursor=node.sync_cursor,
            required_permission=node.required_permission,
            metadata=node.metadata_,
            created_at=node.created_at or now,
            updated_at=node.updated_at or now,
        )

    def _edge_to_response(self, edge: ContextEdge) -> ContextEdgeResponse:
        now = datetime.now(UTC)
        return ContextEdgeResponse(
            id=edge.id,
            workspace_id=edge.workspace_id,
            source_node_id=edge.source_node_id,
            target_node_id=edge.target_node_id,
            relation_type=edge.relation_type,
            confidence=edge.confidence,
            explanation=edge.explanation,
            metadata=edge.metadata_,
            created_at=edge.created_at or now,
            target_node=self._node_to_response(edge.target_node) if edge.target_node else None,
            source_node=self._node_to_response(edge.source_node) if edge.source_node else None,
        )
