"""Authoring model for a detective case dossier (stored as JSONB).

The dossier is narrative and investigative structure. It never decides the
answer: the formal constraints in the linked puzzle do. Evidence items point
at the constraint ids they stand for (``constraint_ids``); evidence with no
constraint ids is background and does not affect the solution.

``epilogue`` is PRIVATE: it explains the solution and is only returned after
a correct accusation.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]+$", min_length=1, max_length=64)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=2000)]
Short = Annotated[str, StringConstraints(min_length=1, max_length=120)]

EvidenceKind = Literal["testimony", "document", "physical", "forensic", "record"]
Certainty = Literal["confirmed", "estimated", "unknown"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Location(_Model):
    id: Id
    name: Short
    description: Text


class Attribute(_Model):
    label: Short
    value: Short


class SuspectProfile(_Model):
    id: Id  # must be an entity id of the anchor category
    occupation: Short
    description: Text
    attributes: tuple[Attribute, ...] = ()
    alibi: Text | None = None
    statement: Text | None = None


class EvidenceItem(_Model):
    id: Id
    title: Short
    kind: EvidenceKind
    description: Text
    location_id: Id | None = None
    suspect_ids: tuple[Id, ...] = ()
    event_ids: tuple[Id, ...] = ()
    # Formal constraints this evidence stands for. Empty = background only.
    constraint_ids: tuple[Id, ...] = ()


class TimelineEvent(_Model):
    id: Id
    # "HH:MM" when known. None when only the relative order is known.
    time: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")] | None = None
    # Position in the known sequence; None means the order is not established.
    sequence: int | None = Field(default=None, ge=0, le=1000)
    title: Short
    description: Text
    location_id: Id | None = None
    suspect_ids: tuple[Id, ...] = ()
    certainty: Certainty = "confirmed"


class Relationship(_Model):
    a: Id
    b: Id
    kind: Short
    description: Text


class Question(_Model):
    """One part of the accusation: a non-anchor category to fill in per suspect."""

    category: Id
    prompt: Short


class Culprit(_Model):
    """Who the case asks about: the suspect paired with ``entity``."""

    category: Id
    entity: Id
    question: Short
    rule: Text  # why that pairing identifies the culprit (shown to players)


class CaseDossier(_Model):
    premise: Text
    objectives: tuple[Short, ...] = Field(min_length=1, max_length=10)
    setting: Text
    locations: tuple[Location, ...] = Field(default=(), max_length=20)
    suspects: tuple[SuspectProfile, ...] = Field(min_length=2, max_length=12)
    evidence: tuple[EvidenceItem, ...] = Field(min_length=1, max_length=40)
    timeline: tuple[TimelineEvent, ...] = Field(default=(), max_length=40)
    relationships: tuple[Relationship, ...] = Field(default=(), max_length=40)
    questions: tuple[Question, ...] = Field(min_length=1, max_length=8)
    culprit: Culprit
    epilogue: Text  # PRIVATE
