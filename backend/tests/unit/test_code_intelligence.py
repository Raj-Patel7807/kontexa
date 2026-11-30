"""Unit and evaluation tests for Code Intelligence, AST parsing, and codebase search."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from kontexa.ai.gateway import AIGateway
from kontexa.ai.providers.mock import MockAIProvider
from kontexa.code.chunker import CodeAwareChunker
from kontexa.code.parser import (
    detect_language,
    parse_code_file,
)
from kontexa.core.config import Settings
from kontexa.schemas.code import CodeQuestionRequest, CodeSearchRequest
from kontexa.schemas.rag import ChunkCitation
from kontexa.services.code import CodeSearchService
from kontexa.services.workspaces import WorkspaceService


class TestCodeFileParser:
    """Test AST parsing and regex fallback for code symbols and imports."""

    def test_language_detection(self) -> None:
        assert detect_language("src/app.py") == "python"
        assert detect_language("src/index.ts") == "typescript"
        assert detect_language("src/index.tsx") == "typescript"
        assert detect_language("main.go") == "go"
        assert detect_language("lib.rs") == "rust"
        assert detect_language("App.java") == "java"
        assert detect_language("README.md") == "markdown"

    def test_python_ast_symbol_extraction(self) -> None:
        source_code = '''"""Module docstring."""
import os
from typing import List

class AuthService:
    """Authentication manager."""

    def __init__(self, secret: str):
        self.secret = secret

    async def validate_token(self, token: str) -> bool:
        """Validate user token."""
        return True

def standalone_helper(x: int) -> int:
    return x * 2
'''
        result = parse_code_file("kontexa/auth.py", source_code)

        assert result.language == "python"
        assert "os" in result.imports
        assert any("typing" in imp for imp in result.imports)

        symbol_names = [s.name for s in result.symbols]
        assert "AuthService" in symbol_names
        assert "AuthService.validate_token" in symbol_names
        assert "standalone_helper" in symbol_names

        # Verify symbol kinds and line ranges
        auth_service_sym = next(s for s in result.symbols if s.name == "AuthService")
        assert auth_service_sym.kind.value == "class"
        assert auth_service_sym.line_start == 5

        token_sym = next(s for s in result.symbols if s.name == "AuthService.validate_token")
        assert token_sym.kind.value == "method"
        assert token_sym.docstring == "Validate user token."

    def test_typescript_regex_symbol_extraction(self) -> None:
        source_code = """import { useState } from 'react';
import type { User } from './types';

export interface AuthContext {
  token: string;
}

export class SessionClient {
  public connect() {}
}

export function verifySession(ctx: AuthContext): boolean {
  return true;
}

export const helperFn = () => {};
"""
        result = parse_code_file("frontend/src/auth.ts", source_code)

        assert result.language == "typescript"
        assert "react" in result.imports

        symbol_names = [s.name for s in result.symbols]
        assert "AuthContext" in symbol_names
        assert "SessionClient" in symbol_names
        assert "verifySession" in symbol_names
        assert "helperFn" in symbol_names

    def test_unsupported_language_degrades_gracefully(self) -> None:
        result = parse_code_file("docs/README.txt", "Some plain text content")
        assert result.language == "text"
        assert result.symbols == []
        assert result.imports == []

    def test_syntax_error_python_degrades_gracefully(self) -> None:
        # Invalid python syntax should not crash, falls back to empty or regex
        broken_code = "def unclosed_function(:\n    print('broken')"
        result = parse_code_file("broken.py", broken_code)
        assert result.language == "python"
        # Should complete without throwing an unhandled exception


class TestCodeAwareChunker:
    """Test line-based and symbol-aware code chunking."""

    def test_chunking_with_line_numbers_and_symbols(self) -> None:
        # Create a 60-line dummy file
        lines = [f"def function_{i}():\n    return {i}" for i in range(1, 61)]
        source_code = "\n".join(lines)

        chunker = CodeAwareChunker(target_lines=30, overlap_lines=5)
        chunks = chunker.chunk_file("math_utils.py", source_code)

        assert len(chunks) > 1
        first_chunk = chunks[0]
        assert first_chunk.path == "math_utils.py"
        assert first_chunk.line_start == 1
        assert first_chunk.line_end == 30
        assert len(first_chunk.symbols) > 0
        assert first_chunk.language == "python"

        # Check content contains code lines
        assert "def function_1():" in first_chunk.content


class TestCodeSearchService:
    """Test semantic search and commit-grounded Q&A against repository chunks."""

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
    def ai_gateway(self) -> AIGateway:
        settings = Settings(
            openai_api_key="mock-test-key",
            gemini_api_key="mock-test-key",
            app_env="test",
        )
        gateway = AIGateway(settings=settings)
        # Register and configure mock provider
        mock_provider = MockAIProvider()
        mock_provider.set_canned_response(
            "Based on the repository code, authentication is handled in "
            "`kontexa/auth.py:10-25` via `AuthService.validate_token`."
        )
        gateway._providers["mock"] = mock_provider
        gateway._default_provider_name = "mock"
        return gateway

    @pytest.mark.asyncio
    async def test_search_code_with_symbol_filter(
        self, mock_db_session: AsyncMock, mock_ws_service: AsyncMock, ai_gateway: AIGateway
    ) -> None:
        mock_search_engine = AsyncMock()
        mock_citation_1 = ChunkCitation(
            document_id=uuid.uuid4(),
            document_title="kontexa/auth.py",
            chunk_index=0,
            similarity_score=0.92,
            snippet=(
                "// File: kontexa/auth.py (Lines 10-35)\n"
                "class AuthService:\n"
                "    def validate_token(self): pass"
            ),
            metadata={
                "source_type": "repository",
                "path": "kontexa/auth.py",
                "symbols": ["AuthService", "validate_token"],
                "language": "python",
                "commit_sha": "a1b2c3d4e5f6",
                "repository_id": str(uuid.uuid4()),
                "repository_full_name": "kontexa/kontexa",
            },
        )
        mock_citation_2 = ChunkCitation(
            document_id=uuid.uuid4(),
            document_title="kontexa/billing.py",
            chunk_index=1,
            similarity_score=0.75,
            snippet="// File: kontexa/billing.py (Lines 1-20)\nclass BillingService: pass",
            metadata={
                "source_type": "repository",
                "path": "kontexa/billing.py",
                "symbols": ["BillingService"],
                "language": "python",
                "commit_sha": "a1b2c3d4e5f6",
                "repository_id": str(uuid.uuid4()),
                "repository_full_name": "kontexa/kontexa",
            },
        )
        mock_search_engine.search = AsyncMock(
            return_value=([mock_citation_1, mock_citation_2], MagicMock())
        )

        service = CodeSearchService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            ai_gateway=ai_gateway,
            search_engine=mock_search_engine,
        )

        workspace_id = uuid.uuid4()
        project_id = uuid.uuid4()
        user_id = uuid.uuid4()

        req = CodeSearchRequest(
            query="authentication token verification",
            symbol_name="AuthService",
            top_k=5,
        )

        response = await service.search_code(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
            request=req,
        )

        assert response.total_hits == 1
        citation = response.citations[0]
        assert citation.file_path == "kontexa/auth.py"
        assert citation.line_start == 10
        assert citation.line_end == 35
        assert "AuthService" in citation.symbols
        assert citation.commit_sha == "a1b2c3d4e5f6"

    @pytest.mark.asyncio
    async def test_answer_codebase_question_grounded(
        self, mock_db_session: AsyncMock, mock_ws_service: AsyncMock, ai_gateway: AIGateway
    ) -> None:
        mock_search_engine = AsyncMock()
        mock_citation = ChunkCitation(
            document_id=uuid.uuid4(),
            document_title="kontexa/auth.py",
            chunk_index=0,
            similarity_score=0.95,
            snippet=(
                "// File: kontexa/auth.py (Lines 10-25)\n"
                "class AuthService:\n"
                "    async def validate_token(self): pass"
            ),
            metadata={
                "source_type": "repository",
                "path": "kontexa/auth.py",
                "symbols": ["AuthService", "validate_token"],
                "language": "python",
                "commit_sha": "f1e2d3c4b5a6",
                "repository_id": str(uuid.uuid4()),
                "repository_full_name": "kontexa/kontexa",
            },
        )
        mock_search_engine.search = AsyncMock(return_value=([mock_citation], MagicMock()))

        service = CodeSearchService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            ai_gateway=ai_gateway,
            search_engine=mock_search_engine,
        )

        workspace_id = uuid.uuid4()
        project_id = uuid.uuid4()
        user_id = uuid.uuid4()

        req = CodeQuestionRequest(question="Where is token validation implemented?", top_k=5)
        response = await service.answer_codebase_question(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
            request=req,
        )

        assert response.is_grounded is True
        assert len(response.citations) == 1
        assert response.citations[0].file_path == "kontexa/auth.py"
        assert response.citations[0].line_start == 10
        assert "AuthService.validate_token" in response.answer

    @pytest.mark.asyncio
    async def test_answer_codebase_question_refusal_when_no_code_found(
        self, mock_db_session: AsyncMock, mock_ws_service: AsyncMock, ai_gateway: AIGateway
    ) -> None:
        mock_search_engine = AsyncMock()
        mock_search_engine.search = AsyncMock(return_value=([], MagicMock()))

        service = CodeSearchService(
            db=mock_db_session,
            ws_service=mock_ws_service,
            ai_gateway=ai_gateway,
            search_engine=mock_search_engine,
        )

        workspace_id = uuid.uuid4()
        project_id = uuid.uuid4()
        user_id = uuid.uuid4()

        req = CodeQuestionRequest(question="What is the nuclear launch code?", top_k=5)
        response = await service.answer_codebase_question(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
            request=req,
        )

        assert response.is_grounded is False
        assert len(response.citations) == 0
        assert "I cannot find evidence for this in the indexed repository code" in response.answer
