"""The analyses themselves: gather context, ask the model and check what it returns."""

import ast
import logging
import textwrap
import uuid
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kontexa.agent.context import repository_context
from kontexa.agent.explorer import Explorer
from kontexa.agent.tools import RepositoryTools
from kontexa.ai.gateway import AIGateway, UsageContext
from kontexa.ai.structured import fence, generate_structured
from kontexa.analysis.diff import DiffFile, parse_diff
from kontexa.analysis.schemas import (
    Explanation,
    Finding,
    FindingList,
    GeneratedTests,
    Investigation,
    ReviewResult,
)
from kontexa.analysis.static_rules import StaticFinding, run_static_rules
from kontexa.codeintel.languages import GRAMMARS, detect_language
from kontexa.codeintel.parser import parse_source
from kontexa.core.exceptions import KontexaError, ResourceNotFoundError, ValidationError
from kontexa.database.models import AnalysisFinding, CodeSymbol, Repository, RepositoryFile
from kontexa.github.client import GitHubClient
from kontexa.repositories.files import file_dependencies, file_symbols, get_file, symbol_relations
from kontexa.retrieval.grounding import number_lines, verify_citations

logger = logging.getLogger(__name__)

MAX_FILE_CHARS = 80_000
MAX_DIFF_CHARS = 100_000
MIN_CONFIDENCE = 0.4
MAX_STATIC_REVIEW_FILES = 25

_EXPLAIN = """You explain code to developers who are new to it. Be specific to this code: name the
functions, data and conditions involved. Do not restate the code line by line. Line numbers must
match the numbered listing."""
_BUGS = """You are a senior engineer looking for real defects in one file: wrong results, crashes,
unhandled states, race conditions, resource leaks and security holes. Report only problems you can
demonstrate from the code shown, each with the input or state that triggers it. Ignore style and
missing documentation. Do not report code that is merely defensive. An empty list is a good answer.
Line numbers must match the numbered listing. Confidence is your probability that it is a defect."""
_TESTS = """You write unit tests that a maintainer would merge. Cover normal behaviour, boundaries
and error paths of the code under test. Call only functions and parameters that exist in the code
shown. Use the stated framework, follow the style of the existing test, and mock network, time and
storage. Return a complete, runnable file including imports."""
_REVIEW = """You review a code change. Report problems the change introduces: bugs, security holes,
broken callers, missing error handling and performance regressions. Anchor each finding to lines
that appear in the diff with a line number, and use the exact file path. Do not comment on style,
and do not praise in findings. An empty list of findings is a good answer."""
_INVESTIGATE = """You verify whether a reported defect is real. Confirm it only if the code shows
how it can happen, refute it if the code rules it out, and say inconclusive if the code shown is not
enough. Cite code as [path:start-end]."""


@dataclass
class AnalysisOutcome:
    """Result of a run: JSON for the result column, and findings to store."""

    result: dict
    findings: list[AnalysisFinding] = field(default_factory=list)
    commit: str | None = None


class AnalysisEngine:
    """Runs one analysis for one repository."""

    def __init__(
        self,
        db: AsyncSession,
        gateway: AIGateway,
        github: GitHubClient,
        repo: Repository,
        user_id: uuid.UUID | None,
    ) -> None:
        self.db = db
        self.gateway = gateway
        self.github = github
        self.repo = repo
        self.user_id = user_id
        self.usage = UsageContext(db, repo.workspace_id, user_id, "analysis")

    async def run(self, kind: str, target: dict) -> AnalysisOutcome:
        """Dispatch on the kind of analysis."""
        if kind == "review":
            return await self._review(target)
        file = await get_file(self.db, self.repo.id, target["path"])
        symbols = await file_symbols(self.db, file.id)
        if symbol_id := target.get("symbol_id"):
            symbols = [s for s in symbols if str(s.id) == symbol_id]
            if not symbols:
                raise ResourceNotFoundError("The symbol is no longer in this file.")
        start, end = 1, file.line_count
        if symbol_id:
            start, end = symbols[0].start_line, symbols[0].end_line
        code = "\n".join(file.content.split("\n")[start - 1 : end])
        if len(code) > MAX_FILE_CHARS:
            raise ValidationError("This file is too large. Choose a function or class in it.")
        listing = fence(f"{file.path}:{start}-{end}", number_lines(code, start))
        if kind == "explain":
            outcome = await self._explain(file, symbols, listing, start, end)
        elif kind == "bugs":
            outcome = await self._bugs(file, listing, start, end)
        else:
            outcome = await self._tests(file, listing, code, start)
        outcome.commit = self.repo.indexed_commit
        return outcome

    async def _relations(self, file: RepositoryFile, symbols: list[CodeSymbol]) -> str:
        imports, importers, packages = await file_dependencies(self.db, file.id)
        lines = [
            f"Imports files: {', '.join(imports) or 'none'}",
            f"Imports packages: {', '.join(packages) or 'none'}",
            f"Imported by: {', '.join(importers[:30]) or 'nothing in this repository'}",
        ]
        for symbol in sorted(symbols, key=lambda s: -s.importance)[:12]:
            callers, _ = await symbol_relations(self.db, symbol.id, limit=8)
            if callers:
                names = ", ".join(f"{c['name']} ({c['path']}:{c['line']})" for c in callers)
                lines.append(f"{symbol.qualified_name} is used by: {names}")
        return fence("relations", "\n".join(lines))

    async def _explain(
        self,
        file: RepositoryFile,
        symbols: list[CodeSymbol],
        listing: str,
        start: int,
        end: int,
    ) -> AnalysisOutcome:
        relations = await self._relations(file, symbols)
        explanation = await generate_structured(
            self.gateway,
            system=_EXPLAIN,
            prompt=(
                f"{await repository_context(self.db, self.repo)}\n\nCode:\n{listing}\n\n"
                f"Relations found by static analysis:\n{relations}\n\nExplain this code."
            ),
            schema=Explanation,
            usage=self.usage,
        )
        explanation.key_parts = [
            p for p in explanation.key_parts if start <= p.start_line <= p.end_line <= end
        ]
        return AnalysisOutcome(
            explanation.model_dump() | {"language": file.language, "lines": [start, end]}
        )

    async def _bugs(
        self, file: RepositoryFile, listing: str, start: int, end: int
    ) -> AnalysisOutcome:
        static = [
            f
            for f in run_static_rules(file.language, file.content)
            if f.start_line >= start and f.end_line <= end
        ]
        relations = await self._relations(file, await file_symbols(self.db, file.id))
        known = "\n".join(f"- line {f.start_line}: {f.title}" for f in static) or "none"
        answer = await generate_structured(
            self.gateway,
            system=_BUGS,
            prompt=(
                f"{await repository_context(self.db, self.repo)}\n\nCode:\n{listing}\n\n"
                f"Relations:\n{relations}\n\nAlready found by static rules (do not repeat, unless "
                f"you can add why it matters here):\n{known}"
            ),
            schema=FindingList,
            usage=self.usage,
        )
        valid: list[Finding] = []
        for finding in answer.findings:
            finding.path = file.path
            in_range = start <= finding.start_line <= finding.end_line <= end
            if in_range and finding.confidence >= MIN_CONFIDENCE:
                valid.append(finding)
        findings = self._merge(file.path, static, valid)
        return AnalysisOutcome(
            {
                "language": file.language,
                "lines_checked": end - start + 1,
                "discarded": len(answer.findings) - len(valid),
            },
            findings,
        )

    def _merge(
        self, path: str, static: list[StaticFinding], model: list[Finding]
    ) -> list[AnalysisFinding]:
        """Combine both sources; a model finding next to a rule match confirms the match."""
        merged: list[AnalysisFinding] = []
        remaining = list(model)
        for rule in static:
            match = next(
                (
                    f
                    for f in remaining
                    if f.path == path
                    and f.category == rule.category
                    and abs(f.start_line - rule.start_line) <= 2
                ),
                None,
            )
            if match:
                remaining.remove(match)
            merged.append(
                AnalysisFinding(
                    repository_id=self.repo.id,
                    path=path,
                    start_line=rule.start_line,
                    end_line=rule.end_line,
                    severity=rule.severity,
                    category=rule.category,
                    title=rule.title,
                    description=match.description if match else rule.description,
                    suggestion=(match.suggestion if match else None) or rule.suggestion,
                    source="both" if match else "static",
                    rule_id=rule.rule_id,
                    confidence=max(rule.confidence, match.confidence if match else 0),
                )
            )
        merged.extend(
            AnalysisFinding(repository_id=self.repo.id, source="model", **finding.model_dump())
            for finding in remaining
            if finding.path == path
        )
        return merged

    async def _tests(
        self, file: RepositoryFile, listing: str, code: str, start: int
    ) -> AnalysisOutcome:
        framework = await self._test_framework(file.language)
        example = await self._existing_test(file)
        answer = await generate_structured(
            self.gateway,
            system=_TESTS,
            prompt=(
                f"{await repository_context(self.db, self.repo)}\n\nFramework: {framework}\n\n"
                f"Code under test:\n{listing}\n\nExisting test in this repository:\n{example}"
            ),
            schema=GeneratedTests,
            usage=self.usage,
            max_tokens=12_000,
        )
        problem = syntax_error(answer.test_path, answer.code)
        return AnalysisOutcome(
            answer.model_dump()
            | {
                "framework": framework,
                "language": detect_language(answer.test_path),
                "syntax_error": problem,
                "lines": [start, start + code.count("\n")],
            }
        )

    async def _test_framework(self, language: str) -> str:
        defaults = {
            "python": "pytest",
            "go": "the standard testing package",
            "rust": "built-in #[test]",
            "java": "JUnit 5",
            "ruby": "RSpec",
            "php": "PHPUnit",
            "csharp": "xUnit",
            "cpp": "GoogleTest",
            "c": "Unity",
        }
        if language in defaults:
            return defaults[language]
        stmt = (
            select(RepositoryFile.content)
            .where(
                RepositoryFile.repository_id == self.repo.id,
                RepositoryFile.path.endswith("package.json"),
            )
            .limit(20)
        )
        manifests = " ".join((await self.db.execute(stmt)).scalars())
        for name in ("vitest", "jest", "mocha"):
            if f'"{name}"' in manifests:
                return name
        return "node:test" if "--test" in manifests else "vitest"

    async def _existing_test(self, file: RepositoryFile) -> str:
        """A test of the same language, ideally for this file, as a style reference."""
        stmt = select(RepositoryFile.path).where(
            RepositoryFile.repository_id == self.repo.id,
            RepositoryFile.language == file.language,
            RepositoryFile.path.regexp_match(r"(^|/)(tests?|__tests__|spec)/|[._]test\.|/test_"),
        )
        paths = list((await self.db.execute(stmt)).scalars())
        if not paths:
            return "none"
        stem = PurePosixPath(file.path).stem.lower()
        best = min(paths, key=lambda p: (stem not in p.lower(), len(p)))
        test = await get_file(self.db, self.repo.id, best)
        return fence(best, test.content[:8000])

    async def _review(self, target: dict) -> AnalysisOutcome:
        name = self.repo.full_name
        head: str | None = None
        title = "Pasted diff"
        if number := target.get("pull"):
            pull = await self.github.get_pull(name, number)
            head, title = pull["head"]["sha"], f"#{number} {pull['title']}"
            diff = await self.github.get_diff(name, pull=number)
            intent = fence("pull request", f"{pull['title']}\n\n{pull.get('body') or ''}"[:6000])
        elif commit := target.get("commit"):
            head, title = commit, f"Commit {commit[:7]}"
            diff = await self.github.get_diff(name, commit=commit)
            intent = "not stated"
        else:
            diff, intent = target["diff"], "not stated"
        files = [f for f in parse_diff(diff) if f.lines]
        if not files:
            raise ValidationError("The change contains no reviewable text.")

        shown, omitted, used = [], [], 0
        for file in files:
            if used + len(file.text) > MAX_DIFF_CHARS:
                omitted.append(file.path)
                continue
            shown.append(file)
            used += len(file.text)
        if not shown:
            raise ValidationError("Every changed file is too large to review.")
        changes = "\n\n".join(fence(f.path, f.text) for f in shown)
        review = await generate_structured(
            self.gateway,
            system=_REVIEW,
            prompt=(
                f"{await repository_context(self.db, self.repo)}\n\nIntent:\n{intent}\n\n"
                f"Change:\n{changes}\n\nUsers of the changed code:\n"
                f"{await self._changed_symbol_users(shown)}"
            ),
            schema=ReviewResult,
            usage=self.usage,
            max_tokens=12_000,
        )
        by_path = {f.path: f for f in shown}
        valid = [
            finding
            for finding in review.findings
            if finding.confidence >= MIN_CONFIDENCE and _anchor(finding, by_path.get(finding.path))
        ]
        findings: list[AnalysisFinding] = []
        for index, file in enumerate(shown):
            static: list[StaticFinding] = []
            if index < MAX_STATIC_REVIEW_FILES and not file.deleted:
                static = await self._static_review(file, head)
            findings.extend(self._merge(file.path, static, valid))
        result = review.model_dump(exclude={"findings"}) | {
            "title": title,
            "files": [
                {"path": f.path, "additions": len(f.added), "deletions": f.deletions} for f in files
            ],
            "omitted_files": omitted,
            "discarded": len(review.findings) - len(valid),
            "diff": diff if len(diff) <= MAX_DIFF_CHARS * 2 else None,
        }
        return AnalysisOutcome(result, findings, head)

    async def _static_review(self, file: DiffFile, head: str | None) -> list[StaticFinding]:
        """Rule matches on changed lines, from the whole file when it can be fetched."""
        language = detect_language(file.path)
        if head and language in GRAMMARS:
            try:
                content = await self.github.get_file(self.repo.full_name, file.path, head)
            except KontexaError as exc:  # for example a fork that is not readable
                logger.info("Could not fetch %s for review: %s", file.path, exc.code)
            else:
                found = run_static_rules(language, content)
                return [f for f in found if f.start_line in file.added]
        findings: list[StaticFinding] = []
        for start, block in _added_blocks(file):
            for finding in run_static_rules(language, textwrap.dedent(block)):
                finding.start_line += start - 1
                finding.end_line += start - 1
                findings.append(finding)
        return findings

    async def _changed_symbol_users(self, files: list[DiffFile]) -> str:
        """Callers of symbols that overlap the change, from the index of the base branch."""
        stmt = (
            select(CodeSymbol, RepositoryFile.path)
            .join(RepositoryFile, RepositoryFile.id == CodeSymbol.file_id)
            .where(
                CodeSymbol.repository_id == self.repo.id,
                RepositoryFile.path.in_([f.path for f in files]),
                CodeSymbol.kind.in_(["function", "method", "class"]),
            )
            .order_by(CodeSymbol.importance.desc())
        )
        added = {f.path: f.added for f in files}
        lines: list[str] = []
        for symbol, path in await self.db.execute(stmt):
            changed = any(symbol.start_line <= line <= symbol.end_line for line in added[path])
            if not changed:
                continue
            callers, _ = await symbol_relations(self.db, symbol.id, limit=6)
            if callers:
                users = ", ".join(f"{c['name']} ({c['path']}:{c['line']})" for c in callers)
                lines.append(f"{symbol.qualified_name}: {users}")
            if len(lines) >= 20:
                break
        return fence("callers", "\n".join(lines) or "none known")

    async def investigate(self, finding: AnalysisFinding) -> dict:
        """Let the agent gather evidence for or against a finding."""
        goal = (
            f"Decide whether this reported {finding.category} problem in {finding.path} lines "
            f"{finding.start_line}-{finding.end_line} is real: {finding.title}. "
            f"{finding.description}"
        )
        context = await repository_context(self.db, self.repo)
        tools = RepositoryTools(self.db, self.gateway, self.repo, self.user_id)
        explorer = Explorer(self.gateway, tools, self.usage)
        steps = [step async for step in explorer.run(goal, context)]
        verdict = await generate_structured(
            self.gateway,
            system=_INVESTIGATE,
            prompt=f"Task:\n{goal}\n\nObservations:\n{explorer.transcript}",
            schema=Investigation,
            usage=self.usage,
        )
        checked = [verify_citations(item, tools.evidence) for item in verdict.evidence]
        return verdict.model_dump() | {
            "evidence": [text for text, _ in checked],
            "citations": [c for _, citations in checked for c in citations],
            "steps": steps,
        }


def _added_blocks(file: DiffFile) -> list[tuple[int, str]]:
    """Runs of consecutive added lines with the number of their first line."""
    blocks: list[tuple[int, list[str]]] = []
    for number in sorted(file.added):
        if blocks and blocks[-1][0] + len(blocks[-1][1]) == number:
            blocks[-1][1].append(file.lines[number])
        else:
            blocks.append((number, [file.lines[number]]))
    return [(start, "\n".join(lines)) for start, lines in blocks]


def _anchor(finding: Finding, file: DiffFile | None) -> bool:
    """Accept a finding only if it points at lines shown in the diff; trim it to that range."""
    if file is None or finding.start_line not in file.lines:
        return False
    last = finding.start_line
    while last < finding.end_line and last + 1 in file.lines:
        last += 1
    finding.end_line = last
    return True


def syntax_error(path: str, code: str) -> str | None:
    """Describe a syntax error, or None if the code parses or the language has no grammar."""
    language = detect_language(path)
    if language == "python":
        try:
            ast.parse(code)
        except (SyntaxError, ValueError) as exc:
            return f"{exc}"
        return None
    return "The code has a syntax error." if parse_source(language, code).has_errors else None
