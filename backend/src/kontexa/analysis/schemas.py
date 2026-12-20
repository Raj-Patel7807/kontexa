"""Structured model output for every kind of analysis."""

from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low"]
Category = Literal[
    "bug", "security", "performance", "reliability", "maintainability", "testing", "other"
]


class Finding(BaseModel):
    """One problem at an exact location."""

    path: str = ""
    start_line: int
    end_line: int
    severity: Severity
    category: Category
    title: str = Field(max_length=200)
    description: str = Field(description="What goes wrong and under which input or state")
    suggestion: str | None = Field(default=None, description="How to fix it, with code if short")
    confidence: float = Field(ge=0, le=1)


class FindingList(BaseModel):
    """Problems found in one file."""

    findings: list[Finding]


class KeyPart(BaseModel):
    """An important section of the explained code."""

    name: str
    start_line: int
    end_line: int
    explanation: str


class Explanation(BaseModel):
    """What a piece of code does and how it fits into the repository."""

    summary: str = Field(description="Two or three sentences a new team member understands")
    responsibilities: list[str]
    flow: list[str] = Field(description="What happens at run time, in order")
    key_parts: list[KeyPart]
    dependencies: list[str] = Field(description="What it relies on and why")
    used_by: list[str] = Field(description="Who depends on it, from the references provided")
    caveats: list[str] = Field(description="Edge cases, side effects and surprising behaviour")


class TestCase(BaseModel):
    """One generated test."""

    __test__ = False

    name: str
    covers: str = Field(description="Behaviour or branch it verifies")


class GeneratedTests(BaseModel):
    """A complete test file."""

    test_path: str = Field(description="Repository path following the project's conventions")
    code: str = Field(description="The complete test file")
    cases: list[TestCase]
    notes: list[str] = Field(description="Assumptions, mocks and behaviour that is not covered")


class ReviewResult(BaseModel):
    """Review of a change."""

    summary: str = Field(description="What the change does and the overall assessment")
    risk: Literal["low", "medium", "high"]
    strengths: list[str]
    missing_tests: list[str]
    findings: list[Finding]


class Investigation(BaseModel):
    """Outcome of a deeper look at one finding."""

    verdict: Literal["confirmed", "refuted", "inconclusive"]
    summary: str
    root_cause: str
    evidence: list[str] = Field(description="Facts from the code, each cited as [path:start-end]")
    fix: str | None = Field(description="Recommended fix when the finding is confirmed")
