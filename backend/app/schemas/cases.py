"""Public request/response models for Detective Mysteries.

The only shapes the case API serializes. None has a field for the solution,
the formal definition, or the private epilogue, except ``AccuseResponse``,
which carries the epilogue *only* after a correct accusation.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.arena import Difficulty, Slug

Certainty = Literal["confirmed", "estimated", "unknown"]
EvidenceKind = Literal["testimony", "document", "physical", "forensic", "record"]


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CaseSummary(_Response):
    slug: Slug
    title: str
    summary: str
    setting: str
    difficulty: Difficulty
    version: int
    suspect_count: int
    evidence_count: int
    key_evidence_count: int = Field(description="Evidence items that bear on the solution.")
    event_count: int
    question_count: int
    verified: Literal["UNIQUE"]


class CaseList(_Response):
    items: list[CaseSummary]
    total: int
    limit: int
    offset: int


class LocationOut(_Response):
    id: str
    name: str
    description: str


class AttributeOut(_Response):
    label: str
    value: str


class SuspectOut(_Response):
    id: str
    name: str
    occupation: str
    description: str
    attributes: list[AttributeOut]
    alibi: str | None = Field(description="The suspect's own claim; not verified.")
    statement: str | None = Field(description="The suspect's own statement; not verified.")


class EvidenceOut(_Response):
    id: str
    title: str
    kind: EvidenceKind
    description: str
    location_id: str | None
    suspect_ids: list[str]
    event_ids: list[str]
    constraint_ids: list[str] = Field(description="Formal facts this evidence establishes (empty for background).")
    affects_solution: bool


class EventOut(_Response):
    id: str
    time: str | None
    sequence: int | None = Field(description="Known position in the sequence; null when the order is not established.")
    title: str
    description: str
    location_id: str | None
    suspect_ids: list[str]
    certainty: Certainty


class RelationshipOut(_Response):
    a: str
    b: str
    kind: str
    description: str


class OptionOut(_Response):
    id: str
    name: str


class QuestionOut(_Response):
    category: str
    category_name: str
    prompt: str
    ordered: bool
    options: list[OptionOut]


class CulpritOut(_Response):
    category: str
    entity: str
    entity_name: str
    question: str
    rule: str


class CaseDetail(_Response):
    slug: Slug
    title: str
    summary: str
    setting_label: str
    difficulty: Difficulty
    version: int
    verified: Literal["UNIQUE"]
    premise: str
    objectives: list[str]
    setting: str
    suspect_category: str = Field(description="Category whose entities are the suspects (the rows of an accusation).")
    locations: list[LocationOut]
    suspects: list[SuspectOut]
    evidence: list[EvidenceOut]
    timeline: list[EventOut]
    relationships: list[RelationshipOut]
    questions: list[QuestionOut]
    culprit: CulpritOut


class AccuseResponse(_Response):
    correct: bool
    message: str
    contradicted_evidence_count: int = Field(description="How many evidence items the accusation contradicts.")
    culprit_name: str | None = Field(description="Only after a correct accusation.")
    epilogue: str | None = Field(description="Only after a correct accusation.")


class CaseHintDetail(_Response):
    kind: Literal["elimination", "assignment"]
    entity: str
    entity_name: str
    category: str
    suspect: str
    suspect_name: str
    explanation: str
    evidence_ids: list[str] = Field(description="Evidence the deduction relies on (may be empty).")
    rule: str | None


class CaseHintResponse(_Response):
    status: Literal["hint", "conflict", "none"]
    message: str
    hint: CaseHintDetail | None
