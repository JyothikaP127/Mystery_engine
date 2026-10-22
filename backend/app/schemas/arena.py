"""Public request/response models for the Logic Puzzle Arena.

These models are the only shapes the Arena API serializes. None of them has
a field for the solution, the formal constraints, or validation internals,
so private data cannot be sent by accident.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]
EntityId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]+$", min_length=1, max_length=64)]

# Hard caps on player input (a maximal puzzle has 96 entities x 12 rows).
MAX_ASSIGNMENT_ENTRIES = 96
MAX_RULED_OUT = 1200

Difficulty = Literal["easy", "medium", "hard"]
PuzzleType = Literal["grid", "ordering", "truth"]


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ------------------------------------------------------------------- listing


class PuzzleSummary(_Response):
    slug: Slug
    title: str
    summary: str
    difficulty: Difficulty
    puzzle_type: PuzzleType
    version: int
    size_label: str = Field(description='Grid size, e.g. "3 x 3" (rows x categories).')
    clue_count: int
    verified: Literal["UNIQUE"] = Field(description="Published puzzles are always proven to have one solution.")


class PuzzleList(_Response):
    items: list[PuzzleSummary]
    total: int
    limit: int
    offset: int


# -------------------------------------------------------------------- detail


class GridEntity(_Response):
    id: str
    name: str


class GridCategory(_Response):
    id: str
    name: str
    ordered: bool
    entities: list[GridEntity]


class Grid(_Response):
    anchor: str = Field(description="Category whose entities are the rows of the grid.")
    categories: list[GridCategory]


class ClueStatement(_Response):
    id: str
    speaker: str | None
    speaker_name: str | None
    text: str


class Clue(_Response):
    id: str
    number: int
    text: str
    statements: list[ClueStatement] = []


class PuzzleDetail(_Response):
    slug: Slug
    title: str
    summary: str
    instructions: str
    difficulty: Difficulty
    puzzle_type: PuzzleType
    version: int
    verified: Literal["UNIQUE"]
    grid: Grid
    clues: list[Clue]


# --------------------------------------------------------------- answer check


class CheckRequest(_Request):
    version: int = Field(ge=1, description="Puzzle version the grid was built from.")
    assignment: dict[EntityId, EntityId] = Field(
        max_length=MAX_ASSIGNMENT_ENTRIES,
        description="Every non-anchor entity id mapped to the row (anchor entity id) it belongs to.",
    )


class CheckResponse(_Response):
    correct: bool
    message: str
    # How many clues the submitted grid breaks (0 when correct). Which clues,
    # and which cells, are deliberately not revealed.
    broken_clue_count: int


# ----------------------------------------------------------------------- hints


class HintRequest(_Request):
    version: int = Field(ge=1)
    placed: dict[EntityId, EntityId] = Field(default_factory=dict, max_length=MAX_ASSIGNMENT_ENTRIES,
                                             description="Entity -> row the player has marked as true.")
    ruled_out: list[tuple[EntityId, EntityId]] = Field(default_factory=list, max_length=MAX_RULED_OUT,
                                                       description="(entity, row) pairs the player has crossed out.")


class HintDetail(_Response):
    kind: Literal["elimination", "assignment"]
    entity: str
    entity_name: str
    category: str
    row: str
    row_name: str
    explanation: str
    clue_ids: list[str] = Field(description="Displayed clues the deduction relies on (may be empty).")
    rule: str | None = Field(description="General grid rule used, when no single clue applies.")


class HintResponse(_Response):
    status: Literal["hint", "conflict", "none"]
    message: str
    hint: HintDetail | None


class ErrorBody(_Response):
    code: str
    message: str
    details: object | None = None


class ErrorResponse(_Response):
    error: ErrorBody


__all__ = [
    "CheckRequest", "CheckResponse", "Clue", "ErrorResponse", "Grid", "HintDetail", "HintRequest",
    "HintResponse", "PuzzleDetail", "PuzzleList", "PuzzleSummary",
]
