"""Mystery Lab request/response models.

Draft content reuses the solver's own models (``solver.model.Category`` and
the ``Constraint`` union), so the Lab can only express constraint types the
solver actually implements. Saving checks the *structure*; logical problems
(dangling references, unequal category sizes, contradictions) are reported
by validation and block publishing.

Everything here is author-only and served under /api/lab. Nothing in these
models is ever returned by the public Arena or Detective Mysteries APIs.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.arena import Difficulty, PuzzleType
from solver.model import Category, Constraint

# Lab size limits (smaller than the solver's maximum, so validation and
# generation stay fast on modest hardware).
LAB_MAX_CATEGORIES = 5
LAB_MAX_ENTITIES = 8
LAB_MAX_CLUES = 60
LAB_MAX_CONSTRAINTS_PER_CLUE = 4

ClueId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]+$", min_length=1, max_length=64)]
DraftSlug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", min_length=1, max_length=80)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LabClue(_Model):
    id: ClueId
    # Player-facing wording. The author is responsible for it matching the
    # formal constraints below; the solver never reads it.
    text: Annotated[str, StringConstraints(max_length=1000)] = ""
    constraints: list[Constraint] = Field(default_factory=list, max_length=LAB_MAX_CONSTRAINTS_PER_CLUE)


class LabDraftContent(_Model):
    title: Annotated[str, StringConstraints(min_length=1, max_length=120)]
    slug: DraftSlug
    summary: Annotated[str, StringConstraints(max_length=300)] = ""
    instructions: Annotated[str, StringConstraints(max_length=2000)] = ""
    difficulty: Difficulty = "easy"
    puzzle_type: PuzzleType = "grid"
    anchor: Annotated[str, StringConstraints(max_length=64)] | None = None
    categories: list[Category] = Field(min_length=2, max_length=LAB_MAX_CATEGORIES)
    clues: list[LabClue] = Field(default_factory=list, max_length=LAB_MAX_CLUES)


# --------------------------------------------------------------------- drafts


class ValidationSummary(_Model):
    revision: int
    status: Literal["INVALID", "INCONSISTENT", "UNIQUE", "MULTIPLE", "UNVERIFIED"]
    eligible_to_publish: bool
    checked_at: datetime


class DraftOut(_Model):
    id: str
    revision: int
    origin: Literal["blank", "generated", "published"]
    # The stored, already-validated LabDraftContent, returned exactly as saved.
    content: dict[str, Any]
    validation: ValidationSummary | None
    published_slug: str | None
    published_version: int | None
    based_on_slug: str | None
    updated_at: datetime
    access: Literal["account", "edit_key"] = Field(
        description="account: owned by the signed-in user; edit_key: an unowned draft opened with its key.")
    published_live: bool = Field(
        default=False, description="True while the puzzle this draft published is live in the Arena.")


class DraftCreated(_Model):
    draft: DraftOut
    # The edit key for an anonymous draft. Returned once; only its hash is
    # stored. Null for drafts created while signed in (they belong to the account).
    token: str | None


class DraftSummary(_Model):
    id: str
    title: str
    slug: str
    revision: int
    origin: Literal["blank", "generated", "published"]
    status: Literal["VALIDATION_NEEDED", "INVALID", "INCONSISTENT", "UNIQUE", "MULTIPLE", "UNVERIFIED"]
    published_slug: str | None
    published_version: int | None
    updated_at: datetime
    access: Literal["account", "edit_key"]


class DraftKey(_Model):
    id: Annotated[str, StringConstraints(max_length=36)]
    token: Annotated[str, StringConstraints(max_length=100)]


class LookupRequest(_Model):
    drafts: list[DraftKey] = Field(max_length=50)


class LookupResponse(_Model):
    items: list[DraftSummary]


class CreateRequest(_Model):
    content: LabDraftContent | None = None  # None = start from the built-in template


class UpdateRequest(_Model):
    revision: int = Field(ge=1, description="The revision this edit was based on.")
    content: LabDraftContent


class PublishRequest(_Model):
    revision: int = Field(ge=1)


class PublishResponse(_Model):
    slug: str
    version: int
    outcome: Literal["created", "new_version", "unchanged", "republished"]
    message: str


class UnpublishResponse(_Model):
    slug: str
    outcome: Literal["unpublished", "already_unpublished"]
    message: str


# ----------------------------------------------------------------- validation


class Issue(_Model):
    path: str
    code: str
    message: str
    clue_id: str | None = None


class Ambiguity(_Model):
    """An item whose row differs between two valid solutions."""

    entity: str
    entity_name: str
    rows: list[str]


class SolverReport(_Model):
    status: Literal["INCONSISTENT", "UNIQUE", "MULTIPLE", "UNVERIFIED"]
    exhaustive: bool
    proven: bool = Field(description="True only when the status is backed by an exhaustive search.")
    solutions_found: int
    proven_solution_count: int | None
    stop_reason: str | None
    nodes: int
    elapsed_ms: float
    forced_deductions: int
    limits: dict[str, int]
    # INCONSISTENT found by propagation alone: the contradiction and its clues.
    contradiction: str | None = None
    contradiction_clue_ids: list[str] = []
    # MULTIPLE: items placed differently in two valid solutions (not the solutions).
    ambiguities: list[Ambiguity] = []
    # UNIQUE only, author-only: the proven solution as {row: {category: entity}}.
    solution: dict[str, dict[str, str]] | None = None
    solution_verified: bool | None = None


class ValidationReport(_Model):
    draft_id: str
    revision: int
    checked_at: datetime
    definition_valid: bool
    issues: list[Issue]
    solver: SolverReport | None
    publish_blockers: list[str]
    eligible_to_publish: bool


# ----------------------------------------------------------------- generation


class GenerateRequest(_Model):
    size: int = Field(default=3, ge=3, le=5, description="Entities per category.")
    categories: int = Field(default=3, ge=2, le=4)
    ordered: bool = Field(default=False, description="Include an ordered category (positions).")
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


class GenerationReport(_Model):
    seed: int
    attempts: int
    candidate_clues: int
    final_clues: int
    solver_calls: int
    elapsed_ms: float
    minimal: bool = Field(description="True only if removing any single remaining clue was shown to break uniqueness.")
    notes: list[str]


class GenerateResponse(_Model):
    draft: DraftOut
    token: str | None
    report: GenerationReport
