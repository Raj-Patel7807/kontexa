"""Structured model output for planning, editing and verification."""

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, Field


class PlannedFile(BaseModel):
    """A file the plan touches."""

    path: str
    action: Literal["modify", "create", "delete"]
    reason: str


class PlanStep(BaseModel):
    """One reviewable unit of work."""

    title: str = Field(max_length=200)
    description: str = Field(description="What changes and how, specific to this code")
    files: list[PlannedFile] = Field(min_length=1)


class Plan(BaseModel):
    """What the agent intends to do."""

    summary: str
    approach: str = Field(description="Why this approach fits the existing code")
    steps: list[PlanStep] = Field(min_length=1, max_length=12)
    acceptance_criteria: list[str] = Field(min_length=1)
    test_strategy: str
    risks: list[str]
    assumptions: list[str]

    @property
    def files(self) -> dict[str, str]:
        """Every planned path and its action; creating a file wins over modifying it later."""
        actions: dict[str, str] = {}
        for step in self.steps:
            for file in step.files:
                if actions.get(file.path) != "create" or file.action == "delete":
                    actions[file.path] = file.action
        return actions

    def digest(self, base_commit: str) -> str:
        """Hash of exactly what a person approves."""
        content = json.dumps([base_commit, self.model_dump()], sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()


class Edit(BaseModel):
    """Replace one exact, unique passage of an existing file."""

    path: str
    search: str = Field(description="Text copied exactly from the file, without line numbers")
    replace: str


class NewFile(BaseModel):
    """A file to create, or to replace completely."""

    path: str
    content: str


class ChangeSet(BaseModel):
    """Changes for one step."""

    edits: list[Edit]
    new_files: list[NewFile]
    deleted_files: list[str]
    note: str = Field(description="One sentence on what was done")


class CriterionCheck(BaseModel):
    """Whether one acceptance criterion is met."""

    criterion: str
    met: bool
    explanation: str


class RequirementCheck(BaseModel):
    """Independent review of the patch against the task."""

    criteria: list[CriterionCheck]
    concerns: list[str] = Field(description="Defects or risks in the patch, if any")
