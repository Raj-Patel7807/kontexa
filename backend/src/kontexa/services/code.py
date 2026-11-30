"""Domain service for codebase intelligence, symbol lookup, and repository-aware Q&A."""

import logging
import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import LLMMessage, LLMRequest
from kontexa.knowledge.hybrid import HybridSearchEngine
from kontexa.schemas.code import (
    CodeAnswerResponse,
    CodeCitation,
    CodeQuestionRequest,
    CodeSearchRequest,
    CodeSearchResponse,
)
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)

CODE_QA_SYSTEM_PROMPT = """You are Kontexa Code Intelligence, an engineering assistant.
Your answers must be concrete, accurate, and strictly grounded in the provided codebase snippets.

CITATION & LINE RANGE POLICY:
- Always cite the exact file path and line numbers (e.g. `[src/auth.py:42-80]`).
- Specify the symbol names (functions, classes, methods) involved.
- If asking "what calls this function?" or "where is X handled?", summarize relevant call sites.
- Do NOT claim full semantic understanding of the entire codebase outside the provided snippets.
- If the provided code snippets do not contain sufficient evidence to answer, state clearly:
  "I cannot find evidence for this in the indexed repository code."
"""


class CodeSearchService:
    """Service providing codebase symbol lookups, semantic code retrieval, and repository Q&A."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        ai_gateway: AIGateway | None = None,
        search_engine: HybridSearchEngine | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.ai_gateway = ai_gateway or AIGateway()
        self.search_engine = search_engine or HybridSearchEngine(db=db, ai_gateway=self.ai_gateway)

    async def search_code(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: CodeSearchRequest,
    ) -> CodeSearchResponse:
        """Perform hybrid search across indexed repository files with exact line ranges."""
        await self.ws_service.require_workspace_access(
            workspace_id=workspace_id,
            user_id=user_id,
            required_role=WorkspaceRole.VIEWER,
        )
        await self.ws_service.get_project(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
        )

        # 1. Execute hybrid search
        citations_raw, diagnostics = await self.search_engine.search(
            workspace_id=workspace_id,
            project_id=project_id,
            query=request.query,
            top_k=request.top_k * 2,
            min_score=0.05,
        )

        code_citations: list[CodeCitation] = []
        for cite in citations_raw:
            meta = cite.metadata or {}
            # Only consider documents originating from repository sync
            if meta.get("source_type") != "repository":
                continue

            if request.repository_id and meta.get("repository_id") != str(request.repository_id):
                continue

            # Parse line numbers from header if available
            line_start = 1
            line_end = 40
            match = re.search(r"\(Lines (\d+)-(\d+)\)", cite.snippet)
            if match:
                line_start = int(match.group(1))
                line_end = int(match.group(2))

            symbols = meta.get("symbols", [])
            if request.symbol_name and request.symbol_name.lower() not in [
                s.lower() for s in symbols
            ]:
                continue

            repo_id = uuid.UUID(meta["repository_id"]) if "repository_id" in meta else uuid.uuid4()

            code_citations.append(
                CodeCitation(
                    repository_id=repo_id,
                    repository_name=meta.get("repository_full_name", cite.document_title),
                    file_path=meta.get("path", cite.document_title),
                    line_start=line_start,
                    line_end=line_end,
                    commit_sha=meta.get("commit_sha", "unknown"),
                    symbols=symbols,
                    similarity_score=cite.similarity_score,
                    snippet=cite.snippet,
                    language=meta.get("language", "text"),
                )
            )
            if len(code_citations) >= request.top_k:
                break

        return CodeSearchResponse(
            query=request.query,
            citations=code_citations,
            total_hits=len(code_citations),
        )

    async def answer_codebase_question(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: CodeQuestionRequest,
        model: str | None = None,
    ) -> CodeAnswerResponse:
        """Answer repository technical questions grounded in exact line ranges and files."""
        # 1. Search relevant code chunks
        search_req = CodeSearchRequest(
            query=request.question,
            repository_id=request.repository_id,
            top_k=request.top_k,
        )
        search_res = await self.search_code(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
            request=search_req,
        )

        citations = search_res.citations

        # 2. Check evidence existence
        if not citations:
            return CodeAnswerResponse(
                question=request.question,
                answer=(
                    "I cannot find evidence for this in the indexed repository code. "
                    "Ensure the repository has been synced and indexable code files exist."
                ),
                citations=[],
                commit_sha=None,
                is_grounded=False,
            )

        # 3. Assemble code context with exact line citations
        context_blocks = []
        for i, cite in enumerate(citations, start=1):
            commit_tag = cite.commit_sha[:8] if cite.commit_sha else "head"
            context_blocks.append(
                f'<code_snippet index="{i}" file="{cite.file_path}" '
                f'lines="{cite.line_start}-{cite.line_end}" commit="{commit_tag}">\n'
                f"{cite.snippet}\n"
                f"</code_snippet>"
            )

        assembled_context = "\n\n".join(context_blocks)
        user_prompt = (
            f"<codebase_context>\n{assembled_context}\n</codebase_context>\n\n"
            f"Question: {request.question}\n\n"
            f"Provide an architectural explanation citing exact files and line numbers."
        )

        # 4. Dispatch to LLM
        llm_req = LLMRequest(
            messages=[LLMMessage(role="user", content=user_prompt)],
            system_prompt=CODE_QA_SYSTEM_PROMPT,
            model=model,
            temperature=0.1,  # Low temperature for deterministic code analysis
        )

        llm_res = await self.ai_gateway.generate_chat(
            llm_req,
            user_id=user_id,
            workspace_id=workspace_id,
        )

        primary_commit = citations[0].commit_sha if citations else None

        return CodeAnswerResponse(
            question=request.question,
            answer=llm_res.content,
            citations=citations,
            commit_sha=primary_commit,
            is_grounded=True,
        )
