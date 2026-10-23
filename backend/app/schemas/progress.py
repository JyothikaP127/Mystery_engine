"""Saved-progress request/response models (signed-in players only).

``state`` is the player's own work. Every id in it is checked against the
exact published version before it is stored. Completion (``status``,
``solved_at``), attempt counts, and history are written only by the server.
None of these models has a field for a solution; a case's culprit name and
epilogue are included only after the player's own server-verified correct
accusation.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.arena import EntityId, Slug

CellKey = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]{1,64}\|[A-Za-z0-9_\-]{1,64}$")]

ARENA_NOTES_LIMIT = 2000
CASE_NOTES_LIMIT = 4000
MAX_MARKS = 1200
MAX_HYPOTHESES = 200
MAX_FACTS = 150
HISTORY_LIMIT = 50


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------------------------- state


class Mark(_Model):
    value: Literal["yes", "no"]
    source: Literal["player", "hint"]


class ArenaState(_Model):
    marks: dict[CellKey, Mark] = Field(default_factory=dict, max_length=MAX_MARKS,
                                       description='"entity|row" -> mark, for this exact version.')
    notes: Annotated[str, StringConstraints(max_length=ARENA_NOTES_LIMIT)] = ""


class Hypothesis(_Model):
    id: Annotated[str, StringConstraints(max_length=300)]
    evidence_id: EntityId
    target_type: Literal["suspect", "event"]
    target_id: EntityId
    stance: Literal["implicates", "clears", "relates"]


class ProvenFact(_Model):
    """A deduction the player accepted from a server hint (a notebook entry, not trusted)."""

    kind: Literal["elimination", "assignment"]
    entity: EntityId
    suspect: EntityId
    explanation: Annotated[str, StringConstraints(max_length=400)] = ""
    evidence_ids: list[EntityId] = Field(default_factory=list, max_length=50)


class CaseState(_Model):
    notes: Annotated[str, StringConstraints(max_length=CASE_NOTES_LIMIT)] = ""
    draft: dict[EntityId, EntityId] = Field(default_factory=dict, max_length=96,
                                            description="Working theory: entity -> suspect.")
    hypotheses: list[Hypothesis] = Field(default_factory=list, max_length=MAX_HYPOTHESES)
    facts: list[ProvenFact] = Field(default_factory=list, max_length=MAX_FACTS)


# ------------------------------------------------------------------ requests


class SaveArenaProgress(_Model):
    version: int = Field(ge=1, description="The published version the state belongs to.")
    revision: int = Field(ge=0, description="The revision this state was based on (0 = nothing saved yet).")
    state: ArenaState


class SaveCaseProgress(_Model):
    version: int = Field(ge=1)
    revision: int = Field(ge=0)
    state: CaseState


class RestartProgress(_Model):
    version: int = Field(ge=1)
    revision: int = Field(ge=0)


# ----------------------------------------------------------------- responses


class HistoryEntry(_Model):
    at: datetime
    correct: bool
    count: int = Field(description="Clues broken (Arena) or evidence contradicted (cases) by that answer.")


class _ProgressMeta(_Model):
    slug: Slug
    version: int
    revision: int = Field(description="0 when nothing has been saved for this version yet.")
    status: Literal["in_progress", "solved"]
    completed: bool = Field(description="True once the server has confirmed a correct answer for this version.")
    solved_at: datetime | None
    attempts: int
    hints_used: int
    history: list[HistoryEntry]
    updated_at: datetime | None


class ArenaProgressOut(_ProgressMeta):
    state: ArenaState


class CaseProgressOut(_ProgressMeta):
    state: CaseState
    culprit_name: str | None = Field(description="Only after a correct accusation.")
    epilogue: str | None = Field(description="Only after a correct accusation.")


class ProgressItem(_Model):
    kind: Literal["arena", "case"]
    slug: str
    title: str
    version: int
    current_version: int | None = Field(description="The version published now (null if unpublished).")
    is_current: bool = Field(description="False when the puzzle or case has been updated since.")
    status: Literal["in_progress", "solved"]
    completed: bool
    solved_at: datetime | None
    attempts: int
    hints_used: int
    placed: int
    total: int
    updated_at: datetime


class Dashboard(_Model):
    arena: list[ProgressItem]
    cases: list[ProgressItem]
