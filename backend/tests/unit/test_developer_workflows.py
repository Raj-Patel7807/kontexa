"""Unit and integration tests for Sprint 18 Developer Intelligence Workflows."""

import json
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.ai.gateway import AIGateway
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.core.config import Settings
from kontexa.schemas.code import CodeCitation, CodeSearchResponse
from kontexa.schemas.workflows import (
    ConfidenceLevel,
    ExplainArchitectureRequest,
    ExplainCodeRequest,
    InvestigateBugRequest,
    ReviewDiffRequest,
    SuggestTestsRequest,
    WorkflowType,
)
from kontexa.services.code import CodeSearchService
from kontexa.services.workflows import DeveloperWorkflowService
from kontexa.services.workspaces import WorkspaceService


class TestDeveloperWorkflowService:
    """Test developer intelligence workflows across all 5 operational pathways."""

    @pytest.fixture
    def mock_db_session(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture
    def mock_ws_service(self) -> AsyncMock:
        service = AsyncMock(spec=WorkspaceService)
        service.require_workspace_access = AsyncMock(return_value="owner")
        service.get_project = AsyncMock(return_value=MagicMock())
        return service

    @pytest.fixture
    def mock_code_service(self) -> AsyncMock:
        service = AsyncMock(spec=CodeSearchService)
        # Default mock code citation
        citation = CodeCitation(
            repository_id=uuid.uuid4(),
            repository_name="kontexa/kontexa",
            file_path="src/auth.py",
            line_start=15,
            line_end=45,
            commit_sha="a1b2c3d4e5f6",
            symbols=["validate_token"],
            similarity_score=0.91,
            snippet="def validate_token(token: str): pass",
            language="python",
        )
        service.search_code = AsyncMock(
            return_value=CodeSearchResponse(
                query="test",
                citations=[citation],
                total_hits=1,
            )
        )
        return service

    @pytest.fixture
    def ai_gateway(self) -> AIGateway:
        settings = Settings(
            openai_api_key="mock-key",
            gemini_api_key="mock-key",
            app_env="test",
        )
        gateway = AIGateway(settings=settings)
        mock_provider = MockAIProvider()

        canned_payload = {
            "summary": "Authentication validates bearer JWT tokens and loads active user sessions.",
            "detailed_analysis": (
                "The function inspects authorization headers, validates cryptographic "
                "signatures, and maps session UUIDs to users."
            ),
            "verified_evidence": [
                "src/auth.py:15 defines validate_token",
                "Uses HMAC-SHA256 verification",
            ],
            "hypotheses": [
                "May fail under high load if session caching is not configured",
            ],
            "confidence": "high",
            "uncertainty_notes": "Database connection pool timeout was not inspected.",
        }
        mock_provider.set_canned_response(json.dumps(canned_payload))
        gateway._providers["mock"] = mock_provider
        gateway._default_provider_name = "mock"
        return gateway

    @pytest.mark.asyncio
    async def test_explain_code_workflow(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
        ai_gateway: AIGateway,
    ) -> None:
        service = DeveloperWorkflowService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            ai_gateway=ai_gateway,
        )

        req = ExplainCodeRequest(
            code_snippet="def validate_token(token: str) -> bool:\n    return len(token) > 0\n",
            file_path="src/auth.py",
            line_start=15,
            line_end=17,
        )

        res = await service.explain_code(
            workspace_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            request=req,
        )

        assert res.workflow_type == WorkflowType.EXPLAIN_CODE
        assert "Authentication validates bearer JWT tokens" in res.summary
        assert len(res.verified_evidence) == 2
        assert len(res.hypotheses) == 1
        assert res.confidence == ConfidenceLevel.HIGH
        assert len(res.citations) == 1
        assert res.citations[0].file_path == "src/auth.py"

    @pytest.mark.asyncio
    async def test_explain_architecture_workflow(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
        ai_gateway: AIGateway,
    ) -> None:
        service = DeveloperWorkflowService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            ai_gateway=ai_gateway,
        )

        req = ExplainArchitectureRequest(
            subsystem_or_topic="Authentication & Authorization",
            depth="standard",
        )

        res = await service.explain_architecture(
            workspace_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            request=req,
        )

        assert res.workflow_type == WorkflowType.EXPLAIN_ARCHITECTURE
        assert res.confidence == ConfidenceLevel.HIGH
        assert len(res.citations) >= 1

    @pytest.mark.asyncio
    async def test_investigate_bug_workflow(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
        ai_gateway: AIGateway,
    ) -> None:
        service = DeveloperWorkflowService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            ai_gateway=ai_gateway,
        )

        req = InvestigateBugRequest(
            error_message_or_trace="KeyError: 'session_token' at validate_token (src/auth.py:22)",
            observed_behavior="User gets 500 error instead of 401 when header is missing",
        )

        res = await service.investigate_bug(
            workspace_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            request=req,
        )

        assert res.workflow_type == WorkflowType.INVESTIGATE_BUG
        assert res.confidence == ConfidenceLevel.HIGH
        assert len(res.hypotheses) >= 1

    @pytest.mark.asyncio
    async def test_suggest_tests_workflow(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
        ai_gateway: AIGateway,
    ) -> None:
        service = DeveloperWorkflowService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            ai_gateway=ai_gateway,
        )

        req = SuggestTestsRequest(
            target_file_or_symbol="src/auth.py:validate_token",
            framework="pytest",
        )

        res = await service.suggest_tests(
            workspace_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            request=req,
        )

        assert res.workflow_type == WorkflowType.SUGGEST_TESTS
        assert res.confidence == ConfidenceLevel.HIGH

    @pytest.mark.asyncio
    async def test_review_diff_with_static_security_finding(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
        ai_gateway: AIGateway,
    ) -> None:
        service = DeveloperWorkflowService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            ai_gateway=ai_gateway,
        )

        # Diff containing a hardcoded secret pattern
        bad_diff = """--- a/src/config.py
+++ b/src/config.py
@@ -10,3 +10,4 @@
 def get_config():
-    return {}
+    api_key = "1234567890abcdef12345"
+    return {"key": api_key}
"""

        req = ReviewDiffRequest(
            diff_content=bad_diff,
            commit_or_pr_title="Add api key configuration",
        )

        res = await service.review_diff(
            workspace_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            request=req,
        )

        assert res.workflow_type == WorkflowType.REVIEW_DIFF
        # Must detect hardcoded secret pattern via static scanner
        assert len(res.static_findings) >= 1
        finding = res.static_findings[0]
        assert finding.tool_name == "security_heuristic_scanner"
        assert finding.rule_or_check == "hardcoded_secret"
        assert finding.severity == "error"

    @pytest.mark.asyncio
    async def test_workflow_graceful_fallback_on_malformed_llm_json(
        self,
        mock_db_session: AsyncMock,
        mock_ws_service: AsyncMock,
        mock_code_service: AsyncMock,
    ) -> None:
        settings = Settings()
        gateway = AIGateway(settings=settings)
        mock_provider = MockAIProvider()
        # Return plain text that cannot be parsed as JSON
        mock_provider.set_canned_response("Plain text analysis without JSON formatting.")
        gateway._providers["mock"] = mock_provider
        gateway._default_provider_name = "mock"

        service = DeveloperWorkflowService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            code_service=mock_code_service,
            ai_gateway=gateway,
        )

        req = ExplainArchitectureRequest(subsystem_or_topic="Billing Engine")
        res = await service.explain_architecture(
            workspace_id=uuid.uuid4(),
            project_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            request=req,
        )

        assert res.workflow_type == WorkflowType.EXPLAIN_ARCHITECTURE
        # Handled safely without throwing 500 error
        assert "Plain text analysis" in res.detailed_analysis
        assert res.confidence == ConfidenceLevel.LOW
