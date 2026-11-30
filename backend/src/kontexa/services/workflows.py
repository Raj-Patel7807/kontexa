"""Domain service implementing structured Developer Intelligence Workflows.

Workflows provided:
1. Explain Selected Code
2. Explain Architecture
3. Investigate a Reported Bug
4. Suggest Tests
5. Review a Git Diff

All workflows enforce:
- Explicit inputs
- Grounded evidence retrieval from repository chunks
- Line-level citations
- Explicit separation of verified facts from inferential hypotheses
- Honest disclosure of static tool checks vs LLM synthesis
- Visible uncertainty metrics
"""

import json
import logging
import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.ai.gateway import AIGateway
from kontexa.ai.interfaces import LLMMessage, LLMRequest
from kontexa.code.parser import parse_code_file
from kontexa.schemas.code import CodeCitation, CodeSearchRequest
from kontexa.schemas.workflows import (
    ConfidenceLevel,
    ExplainArchitectureRequest,
    ExplainCodeRequest,
    InvestigateBugRequest,
    ReviewDiffRequest,
    StaticAnalysisFinding,
    SuggestTestsRequest,
    WorkflowResultResponse,
    WorkflowType,
)
from kontexa.services.code import CodeSearchService
from kontexa.services.workspaces import WorkspaceRole, WorkspaceService

logger = logging.getLogger(__name__)

WORKFLOW_SYSTEM_PROMPT = """You are the Kontexa Developer Intelligence Engine.
Analyze the user's software engineering workflow request based on retrieved repository evidence.

OUTPUT CONTRACT:
You must respond with a valid JSON object matching this schema:
{
  "summary": "Concise 1-2 sentence executive summary of findings",
  "detailed_analysis": "Comprehensive technical markdown explanation",
  "verified_evidence": [
    "Fact 1 backed by cited file/lines",
    "Fact 2 backed by cited file/lines"
  ],
  "hypotheses": [
    "Inference 1 that requires runtime or developer verification",
    "Inference 2"
  ],
  "confidence": "high" | "medium" | "low" | "uncertain",
  "uncertainty_notes": "Explicit disclosure of what was not found, partial context, or limitations"
}

CRITICAL RULES:
1. DO NOT mix evidence and hypotheses. "verified_evidence" must contain code facts.
2. "hypotheses" must contain informed deductions that cannot be proven 100% from context alone.
3. If no relevant evidence exists, set confidence to "uncertain" and state what is missing.
4. Output raw JSON only. Do not wrap in extra markdown fences if possible.
"""


class DeveloperWorkflowService:
    """Orchestrates structured developer intelligence workflows with honest evidence tracking."""

    def __init__(
        self,
        db: AsyncSession,
        ws_service: WorkspaceService,
        code_service: CodeSearchService,
        ai_gateway: AIGateway | None = None,
    ) -> None:
        self.db = db
        self.ws_service = ws_service
        self.code_service = code_service
        self.ai_gateway = ai_gateway or AIGateway()

    async def _authorize(
        self, workspace_id: uuid.UUID, project_id: uuid.UUID, user_id: uuid.UUID
    ) -> None:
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

    def _run_static_checks_on_code(
        self, code: str, file_path: str | None = None
    ) -> list[StaticAnalysisFinding]:
        """Execute local static AST and heuristic checks without LLM dependency."""
        findings: list[StaticAnalysisFinding] = []
        path_str = file_path or "inline_code"
        parsed = parse_code_file(path_str, code)

        if not parsed.parse_success:
            findings.append(
                StaticAnalysisFinding(
                    tool_name="ast_parser",
                    rule_or_check="syntax_validity",
                    severity="error",
                    file_path=file_path,
                    message=f"Parser encountered syntax error: {parsed.error}",
                )
            )

        # Static pattern: detect hardcoded secret candidates
        secret_patterns = [
            (r'(?i)api[_-]?key\s*=\s*[\'"][A-Za-z0-9_-]{16,}[\'"]', "Hardcoded API key detected"),
            (r'(?i)password\s*=\s*[\'"][^\'"]{6,}[\'"]', "Hardcoded password string detected"),
            (r'(?i)secret\s*=\s*[\'"][A-Za-z0-9_-]{12,}[\'"]', "Hardcoded secret string detected"),
        ]
        for idx, line in enumerate(code.splitlines(), start=1):
            for pat, desc in secret_patterns:
                if re.search(pat, line):
                    findings.append(
                        StaticAnalysisFinding(
                            tool_name="security_heuristic_scanner",
                            rule_or_check="hardcoded_secret",
                            severity="error",
                            file_path=file_path,
                            line_number=idx,
                            message=f"{desc} on line {idx}.",
                        )
                    )

        # Static pattern: detect dangerous eval or exec usage
        for idx, line in enumerate(code.splitlines(), start=1):
            if re.search(r"\b(eval|exec)\s*\(", line):
                findings.append(
                    StaticAnalysisFinding(
                        tool_name="safety_linter",
                        rule_or_check="dynamic_execution",
                        severity="warning",
                        file_path=file_path,
                        line_number=idx,
                        message=f"Dangerous dynamic execution statement on line {idx}.",
                    )
                )

        return findings

    async def explain_code(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: ExplainCodeRequest,
    ) -> WorkflowResultResponse:
        """Workflow 1: Deep dive explanation of selected code and architectural placement."""
        await self._authorize(workspace_id, project_id, user_id)

        # 1. Run local static analysis
        static_findings = self._run_static_checks_on_code(
            request.code_snippet, file_path=request.file_path
        )

        # 2. Retrieve repository context for symbols and call sites
        parsed = parse_code_file(request.file_path or "sample.py", request.code_snippet)
        symbol_queries = [s.name for s in parsed.symbols[:3]]
        query_text = " ".join(symbol_queries) if symbol_queries else request.code_snippet[:150]

        citations: list[CodeCitation] = []
        if query_text.strip():
            search_res = await self.code_service.search_code(
                workspace_id=workspace_id,
                project_id=project_id,
                user_id=user_id,
                request=CodeSearchRequest(
                    query=query_text,
                    repository_id=request.repository_id,
                    top_k=5,
                ),
            )
            citations = search_res.citations

        # 3. Assemble LLM prompt
        context_str = "\n".join(
            f"[{c.file_path}:{c.line_start}-{c.line_end}]\n{c.snippet}" for c in citations
        )
        user_prompt = f"""Workflow: Explain Selected Code
File: {request.file_path or "Inline Selection"}
Lines: {request.line_start or 1}-{request.line_end or "end"}

CODE TO ANALYZE:
```
{request.code_snippet}
```

REPOSITORY CONTEXT:
{context_str or "No related repository chunks found."}

STATIC SCANNER FINDINGS:
{json.dumps([f.model_dump() for f in static_findings], indent=2)}

Provide an architectural explanation describing purpose, inputs, side-effects, and risks.
Separate verified facts from hypotheses."""

        return await self._dispatch_workflow(
            WorkflowType.EXPLAIN_CODE, user_prompt, citations, static_findings
        )

    async def explain_architecture(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: ExplainArchitectureRequest,
    ) -> WorkflowResultResponse:
        """Workflow 2: High-level architectural explanation of a subsystem or layer."""
        await self._authorize(workspace_id, project_id, user_id)

        # Search repository for architectural components
        search_res = await self.code_service.search_code(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
            request=CodeSearchRequest(
                query=f"{request.subsystem_or_topic} architecture module service router",
                repository_id=request.repository_id,
                top_k=8,
            ),
        )
        citations = search_res.citations

        context_str = "\n".join(
            f"[{c.file_path}:{c.line_start}-{c.line_end}]\n{c.snippet}" for c in citations
        )

        user_prompt = f"""Workflow: Explain Architecture
Topic / Subsystem: {request.subsystem_or_topic}
Depth: {request.depth}

RETRIEVED ARCHITECTURAL CONTEXT:
{context_str or "No indexed files matched this subsystem query."}

Explain the component boundaries, data flow, and design patterns.
Clearly distinguish between verified implementations and architectural inferences."""

        return await self._dispatch_workflow(
            WorkflowType.EXPLAIN_ARCHITECTURE, user_prompt, citations, []
        )

    async def investigate_bug(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: InvestigateBugRequest,
    ) -> WorkflowResultResponse:
        """Workflow 3: Investigate reported error, stack trace, or buggy behavior."""
        await self._authorize(workspace_id, project_id, user_id)

        # Extract symbols or paths mentioned in error trace
        query = f"{request.error_message_or_trace[:200]} {request.observed_behavior[:100]}"
        search_res = await self.code_service.search_code(
            workspace_id=workspace_id,
            project_id=project_id,
            user_id=user_id,
            request=CodeSearchRequest(
                query=query,
                repository_id=request.repository_id,
                top_k=7,
            ),
        )
        citations = search_res.citations

        context_str = "\n".join(
            f"[{c.file_path}:{c.line_start}-{c.line_end}]\n{c.snippet}" for c in citations
        )

        user_prompt = f"""Workflow: Investigate Bug
Error / Trace:
{request.error_message_or_trace}

Observed Behavior:
{request.observed_behavior}

Candidate Files: {request.relevant_files}

RETRIEVED CODE CONTEXT:
{context_str or "No relevant code files retrieved."}

Analyze the root cause.
Distinguish confirmed evidence from hypotheses (assumptions about inputs or race conditions)."""

        return await self._dispatch_workflow(
            WorkflowType.INVESTIGATE_BUG, user_prompt, citations, []
        )

    async def suggest_tests(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: SuggestTestsRequest,
    ) -> WorkflowResultResponse:
        """Workflow 4: Recommend test strategy, edge cases, and test implementation code."""
        await self._authorize(workspace_id, project_id, user_id)

        # Retrieve target code and existing tests
        citations: list[CodeCitation] = []
        if not request.source_code:
            search_res = await self.code_service.search_code(
                workspace_id=workspace_id,
                project_id=project_id,
                user_id=user_id,
                request=CodeSearchRequest(
                    query=f"{request.target_file_or_symbol} test",
                    repository_id=request.repository_id,
                    top_k=6,
                ),
            )
            citations = search_res.citations

        static_findings = []
        if request.source_code:
            static_findings = self._run_static_checks_on_code(
                request.source_code, file_path=request.target_file_or_symbol
            )

        context_str = "\n".join(
            f"[{c.file_path}:{c.line_start}-{c.line_end}]\n{c.snippet}" for c in citations
        )

        user_prompt = f"""Workflow: Suggest Tests
Target File/Symbol: {request.target_file_or_symbol}
Framework: {request.framework or "autodetect"}

PROVIDED SOURCE CODE:
{request.source_code or "See retrieved context below"}

RETRIEVED CODE & EXISTING TESTS:
{context_str or "No existing tests or code retrieved."}

STATIC CHECKS:
{json.dumps([f.model_dump() for f in static_findings], indent=2)}

Suggest comprehensive test scenarios covering happy path, edge cases, and errors.
Differentiate between verified existing test patterns and newly hypothesized test scenarios."""

        return await self._dispatch_workflow(
            WorkflowType.SUGGEST_TESTS, user_prompt, citations, static_findings
        )

    async def review_diff(
        self,
        workspace_id: uuid.UUID,
        project_id: uuid.UUID,
        user_id: uuid.UUID,
        request: ReviewDiffRequest,
    ) -> WorkflowResultResponse:
        """Workflow 5: Analyze git diff for correctness, performance, and security."""
        await self._authorize(workspace_id, project_id, user_id)

        # Run static checks on diff content
        static_findings = self._run_static_checks_on_code(
            request.diff_content, file_path="git_diff.patch"
        )

        # Extract file paths from diff headers (e.g. `diff --git a/...` or `+++ b/path`)
        file_paths = re.findall(r"\+\+\+ b/([^\n\r]+)", request.diff_content)
        query = " ".join(file_paths[:3]) if file_paths else request.diff_content[:200]

        citations: list[CodeCitation] = []
        if query.strip():
            search_res = await self.code_service.search_code(
                workspace_id=workspace_id,
                project_id=project_id,
                user_id=user_id,
                request=CodeSearchRequest(
                    query=query,
                    repository_id=request.repository_id,
                    top_k=5,
                ),
            )
            citations = search_res.citations

        context_str = "\n".join(
            f"[{c.file_path}:{c.line_start}-{c.line_end}]\n{c.snippet}" for c in citations
        )

        user_prompt = f"""Workflow: Review Diff
Title / Context: {request.commit_or_pr_title or "Code Change"}
Modified Files: {file_paths}

DIFF CONTENT:
```diff
{request.diff_content}
```

RETRIEVED BASELINE CODEBASE CONTEXT:
{context_str or "No existing baseline chunks retrieved."}

STATIC DIFF SCANNING FINDINGS:
{json.dumps([f.model_dump() for f in static_findings], indent=2)}

Perform a thorough code review. Evaluate correctness, security, breaking changes, and performance.
Strictly separate verified facts observed in the diff from speculative hypotheses."""

        return await self._dispatch_workflow(
            WorkflowType.REVIEW_DIFF, user_prompt, citations, static_findings
        )

    async def _dispatch_workflow(
        self,
        workflow_type: WorkflowType,
        user_prompt: str,
        citations: list[CodeCitation],
        static_findings: list[StaticAnalysisFinding],
    ) -> WorkflowResultResponse:
        """Execute LLM synthesis and parse structured response with graceful fallback."""
        messages = [
            LLMMessage(role="system", content=WORKFLOW_SYSTEM_PROMPT),
            LLMMessage(role="user", content=user_prompt),
        ]

        llm_req = LLMRequest(
            messages=messages,
            temperature=0.1,
            max_tokens=2500,
        )

        try:
            llm_res = await self.ai_gateway.generate_chat(llm_req)
            raw_text = llm_res.content.strip()

            # Attempt JSON extraction
            # Strip potential ```json fences
            if raw_text.startswith("```"):
                raw_text = re.sub(r"^```(?:json)?\n?", "", raw_text)
                raw_text = re.sub(r"\n?```$", "", raw_text)

            parsed_data = json.loads(raw_text)

            confidence_str = parsed_data.get("confidence", "medium").lower()
            if confidence_str not in [c.value for c in ConfidenceLevel]:
                confidence = ConfidenceLevel.MEDIUM
            else:
                confidence = ConfidenceLevel(confidence_str)

            # Downgrade confidence if citations are empty and no static findings
            if not citations and not static_findings and confidence == ConfidenceLevel.HIGH:
                confidence = ConfidenceLevel.MEDIUM

            return WorkflowResultResponse(
                workflow_type=workflow_type,
                summary=parsed_data.get("summary", "Workflow analysis completed."),
                detailed_analysis=parsed_data.get("detailed_analysis", raw_text),
                verified_evidence=parsed_data.get("verified_evidence", []),
                hypotheses=parsed_data.get("hypotheses", []),
                citations=citations,
                static_findings=static_findings,
                confidence=confidence,
                uncertainty_notes=parsed_data.get("uncertainty_notes"),
                metadata={"tokens_used": llm_res.usage.total_tokens},
            )
        except Exception as exc:
            logger.warning("Error parsing structured workflow JSON response: %s", exc)
            # Safe degradation
            confidence = ConfidenceLevel.UNCERTAIN if not citations else ConfidenceLevel.LOW
            raw_preview = raw_text if "raw_text" in locals() else str(exc)
            msg = f"Analysis encountered parsing issue. Raw response:\n\n{raw_preview}"
            return WorkflowResultResponse(
                workflow_type=workflow_type,
                summary="Workflow executed with partial evidence synthesis.",
                detailed_analysis=msg,
                verified_evidence=[
                    f"Code citation in {c.file_path}:{c.line_start}-{c.line_end}"
                    for c in citations[:3]
                ],
                hypotheses=["Analysis synthesis requires human verification."],
                citations=citations,
                static_findings=static_findings,
                confidence=confidence,
                uncertainty_notes=f"Parsing error or incomplete context: {exc}",
                metadata={"error": str(exc)},
            )
