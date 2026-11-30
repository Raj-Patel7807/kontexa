"""Unit and security isolation tests for normalized context graph and cross-source queries."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.core.config import Settings
from kontexa.core.exceptions import PermissionDeniedError
from kontexa.database.models.context_graph import (
    ContextEdge,
    ContextNode,
    ContextNodeType,
    ContextRelationType,
)
from kontexa.database.models.users import User
from kontexa.schemas.context_graph import CrossSourceQueryRequest
from kontexa.services.context_graph import ContextGraphService
from kontexa.services.workspaces import WorkspaceService


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        connector_encryption_key="0123456789abcdef0123456789abcdef",
        app_env="test",
    )


@pytest.fixture
def mock_db() -> MagicMock:
    session = MagicMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def mock_ws_service() -> MagicMock:
    service = MagicMock(spec=WorkspaceService)
    service.require_workspace_access = AsyncMock()
    return service


@pytest.fixture
def graph_service(
    mock_db: MagicMock, mock_ws_service: MagicMock, test_settings: Settings
) -> ContextGraphService:
    return ContextGraphService(
        db=mock_db,
        ws_service=mock_ws_service,
        settings=test_settings,
    )


@pytest.fixture
def test_user() -> User:
    return User(
        id=uuid.uuid4(),
        email="engineer@example.com",
        name="Staff Engineer",
        is_active=True,
    )


class TestContextGraphService:
    """Test suite verifying node normalization, edge relations, and cross-source queries."""

    @pytest.mark.asyncio
    async def test_upsert_node_creates_new_entity(self, graph_service: ContextGraphService) -> None:
        workspace_id = uuid.uuid4()
        project_id = uuid.uuid4()

        # Mock execute scalar_one_or_none returns None (new node)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        graph_service.db.execute = AsyncMock(return_value=mock_result)

        node = await graph_service.upsert_node(
            workspace_id=workspace_id,
            project_id=project_id,
            provider="linear",
            node_type=ContextNodeType.ISSUE,
            source_id="ENG-404",
            title="ENG-404: Fix CORS headers",
            summary="CORS preflight failure on api route",
            url="https://linear.app/issue/ENG-404",
        )

        assert node.source_id == "ENG-404"
        assert node.provider == "linear"
        assert node.title == "ENG-404: Fix CORS headers"
        graph_service.db.add.assert_called_once()
        graph_service.db.flush.assert_called_once()

    @pytest.mark.asyncio
    async def test_link_nodes_creates_explainable_relation(
        self, graph_service: ContextGraphService
    ) -> None:
        workspace_id = uuid.uuid4()
        src_id = uuid.uuid4()
        tgt_id = uuid.uuid4()

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        graph_service.db.execute = AsyncMock(return_value=mock_result)

        edge = await graph_service.link_nodes(
            workspace_id=workspace_id,
            source_node_id=src_id,
            target_node_id=tgt_id,
            relation_type=ContextRelationType.RESOLVES,
            explanation="PR #42 resolves Linear issue ENG-404 matching branch slug.",
            confidence=0.95,
        )

        assert edge.relation_type == ContextRelationType.RESOLVES
        assert "resolves Linear issue" in edge.explanation
        assert edge.confidence == 0.95
        graph_service.db.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_cross_source_query_returns_correlated_citations(
        self, graph_service: ContextGraphService, test_user: User
    ) -> None:
        workspace_id = uuid.uuid4()
        project_id = uuid.uuid4()

        lin_node = ContextNode(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            provider="linear",
            node_type=ContextNodeType.ISSUE,
            source_id="ENG-101",
            title="ENG-101: Timing leak in auth",
            summary="Use hmac compare digest",
            url="https://linear.app/issue/ENG-101",
            required_permission="viewer",
            metadata_={},
        )
        gh_node = ContextNode(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            project_id=project_id,
            provider="github",
            node_type=ContextNodeType.PULL_REQUEST,
            source_id="org/repo#42",
            title="Draft PR: resolve eng-101 in repo",
            summary="PR resolving ENG-101",
            url="https://github.com/org/repo/pull/42",
            required_permission="viewer",
            metadata_={},
        )

        edge = ContextEdge(
            id=uuid.uuid4(),
            workspace_id=workspace_id,
            source_node_id=gh_node.id,
            target_node_id=lin_node.id,
            relation_type=ContextRelationType.RESOLVES,
            explanation="GitHub PR resolves Linear Issue ENG-101",
            confidence=0.98,
            source_node=gh_node,
            target_node=lin_node,
            metadata_={},
        )

        # Mock query results
        mock_nodes_res = MagicMock()
        mock_nodes_res.scalars.return_value.all.return_value = [lin_node, gh_node]

        mock_edges_res = MagicMock()
        mock_edges_res.scalars.return_value.all.return_value = [edge]

        graph_service.db.execute = AsyncMock(side_effect=[mock_nodes_res, mock_edges_res])

        req = CrossSourceQueryRequest(query="timing leak auth")
        resp = await graph_service.execute_cross_source_query(
            workspace_id=workspace_id,
            user=test_user,
            request=req,
        )

        assert resp.is_grounded is True
        assert len(resp.sources_cited) == 2
        providers = {c.provider for c in resp.sources_cited}
        assert "linear" in providers
        assert "github" in providers
        assert "Cross-tool correlation established" in resp.synthesized_answer
        assert len(resp.correlated_graph) == 1
        assert resp.correlated_graph[0].relation_type == ContextRelationType.RESOLVES

    @pytest.mark.asyncio
    async def test_cross_tenant_access_denied(
        self, graph_service: ContextGraphService, test_user: User
    ) -> None:
        foreign_workspace = uuid.uuid4()
        graph_service.ws_service.require_workspace_access = AsyncMock(
            side_effect=PermissionDeniedError("Access denied to workspace.")
        )

        with pytest.raises(PermissionDeniedError, match="Access denied to workspace"):
            await graph_service.list_workspace_nodes(
                workspace_id=foreign_workspace,
                user=test_user,
            )
