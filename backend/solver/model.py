"""Declarative puzzle definitions.

A puzzle is pure data: categories of entities plus constraints that refer to
entities by id. Nothing here is ever executed as code. All models are frozen
(immutable), so the solver can never modify a caller's puzzle.

The grid model
--------------
* Every category has the same number of entities, ``n``.
* One category is the **anchor** (by default the first). Its entities name
  the ``n`` rows of the solution grid.
* Solving means placing every entity of every other category into exactly one
  row, with each row holding exactly one entity per category.
* An **ordered** category lists its entities in order (first to last), and
  ordering constraints compare positions in that order.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

SCHEMA_VERSION = 1

# Size limits keep every puzzle small enough to solve safely.
MAX_CATEGORIES = 8
MAX_ENTITIES_PER_CATEGORY = 12
MAX_CONSTRAINTS = 500
MAX_STATEMENTS = 20
MAX_CLAIM_DEPTH = 6
MAX_CLAIM_NODES = 64

Identifier = Annotated[
    str, StringConstraints(pattern=r"^[A-Za-z0-9_\-]+$", min_length=1, max_length=64)
]
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
DisplayText = Annotated[str, StringConstraints(max_length=1000)]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# --------------------------------------------------------------------- entities


class Entity(_Frozen):
    id: Identifier
    name: Name


class Category(_Frozen):
    id: Identifier
    name: Name
    # If true, the order of ``entities`` is meaningful (first .. last) and the
    # category can be used with before/after/adjacent/offset.
    ordered: bool = False
    entities: tuple[Entity, ...] = Field(min_length=1, max_length=MAX_ENTITIES_PER_CATEGORY)


# ----------------------------------------------------------------------- claims
# Claims are structured logical statements used by truth-and-lie constraints.
# They are evaluated against a candidate solution; they are never parsed from
# natural language.


class SameClaim(_Frozen):
    """``a`` and ``b`` are in the same row."""

    type: Literal["same"]
    a: Identifier
    b: Identifier


class DifferentClaim(_Frozen):
    """``a`` and ``b`` are in different rows."""

    type: Literal["different"]
    a: Identifier
    b: Identifier


class BeforeClaim(_Frozen):
    """pos(a) < pos(b) in ordered category ``by``."""

    type: Literal["before"]
    a: Identifier
    b: Identifier
    by: Identifier


class AfterClaim(_Frozen):
    """pos(a) > pos(b) in ordered category ``by``."""

    type: Literal["after"]
    a: Identifier
    b: Identifier
    by: Identifier


class AdjacentClaim(_Frozen):
    """|pos(a) - pos(b)| == 1 in ordered category ``by``."""

    type: Literal["adjacent"]
    a: Identifier
    b: Identifier
    by: Identifier


class OffsetClaim(_Frozen):
    """pos(b) - pos(a) == offset in ordered category ``by`` (offset != 0)."""

    type: Literal["offset"]
    a: Identifier
    b: Identifier
    by: Identifier
    offset: int


class NotClaim(_Frozen):
    type: Literal["not"]
    claim: Claim


class AndClaim(_Frozen):
    type: Literal["and"]
    claims: tuple[Claim, ...] = Field(min_length=2, max_length=8)


class OrClaim(_Frozen):
    type: Literal["or"]
    claims: tuple[Claim, ...] = Field(min_length=2, max_length=8)


class IffClaim(_Frozen):
    """``left`` is true exactly when ``right`` is true."""

    type: Literal["iff"]
    left: Claim
    right: Claim


Claim = Annotated[
    Union[
        SameClaim,
        DifferentClaim,
        BeforeClaim,
        AfterClaim,
        AdjacentClaim,
        OffsetClaim,
        NotClaim,
        AndClaim,
        OrClaim,
        IffClaim,
    ],
    Field(discriminator="type"),
]

AtomClaim = Union[SameClaim, DifferentClaim, BeforeClaim, AfterClaim, AdjacentClaim, OffsetClaim]
OrderClaim = Union[BeforeClaim, AfterClaim, AdjacentClaim, OffsetClaim]

NotClaim.model_rebuild()
AndClaim.model_rebuild()
OrClaim.model_rebuild()
IffClaim.model_rebuild()


# ------------------------------------------------------------------ constraints


class _ConstraintBase(_Frozen):
    id: Identifier
    # Optional clue text shown to players. It is display-only: the solver
    # never reads meaning from it.
    text: DisplayText | None = None


class SameConstraint(_ConstraintBase):
    type: Literal["same"]
    a: Identifier
    b: Identifier


class DifferentConstraint(_ConstraintBase):
    type: Literal["different"]
    a: Identifier
    b: Identifier


class FixedConstraint(_ConstraintBase):
    """``entity`` is in the row of anchor entity ``row``."""

    type: Literal["fixed"]
    entity: Identifier
    row: Identifier


class ExcludedConstraint(_ConstraintBase):
    """``entity`` is not in the row of anchor entity ``row``."""

    type: Literal["excluded"]
    entity: Identifier
    row: Identifier


class AllDifferentConstraint(_ConstraintBase):
    """All listed entities are in pairwise different rows."""

    type: Literal["all_different"]
    entities: tuple[Identifier, ...] = Field(min_length=2, max_length=MAX_ENTITIES_PER_CATEGORY * MAX_CATEGORIES)


class BeforeConstraint(_ConstraintBase):
    type: Literal["before"]
    a: Identifier
    b: Identifier
    by: Identifier


class AfterConstraint(_ConstraintBase):
    type: Literal["after"]
    a: Identifier
    b: Identifier
    by: Identifier


class AdjacentConstraint(_ConstraintBase):
    type: Literal["adjacent"]
    a: Identifier
    b: Identifier
    by: Identifier


class OffsetConstraint(_ConstraintBase):
    type: Literal["offset"]
    a: Identifier
    b: Identifier
    by: Identifier
    offset: int


class ClaimConstraint(_ConstraintBase):
    """A structured logical claim that must be true."""

    type: Literal["claim"]
    claim: Claim


class Statement(_Frozen):
    id: Identifier
    # Who says it (an entity id). Informational: truthfulness rules that depend
    # on the speaker are written explicitly as claims.
    speaker: Identifier | None = None
    text: DisplayText | None = None
    claim: Claim


class TruthCountConstraint(_ConstraintBase):
    """Between ``min_true`` and ``max_true`` of the statements are true."""

    type: Literal["truth_count"]
    statements: tuple[Statement, ...] = Field(min_length=1, max_length=MAX_STATEMENTS)
    min_true: int = Field(ge=0)
    max_true: int = Field(ge=0)


Constraint = Annotated[
    Union[
        SameConstraint,
        DifferentConstraint,
        FixedConstraint,
        ExcludedConstraint,
        AllDifferentConstraint,
        BeforeConstraint,
        AfterConstraint,
        AdjacentConstraint,
        OffsetConstraint,
        ClaimConstraint,
        TruthCountConstraint,
    ],
    Field(discriminator="type"),
]

CONSTRAINT_TYPES = (
    "same", "different", "fixed", "excluded", "all_different",
    "before", "after", "adjacent", "offset", "claim", "truth_count",
)
CLAIM_TYPES = ("same", "different", "before", "after", "adjacent", "offset", "not", "and", "or", "iff")
ORDER_TYPES = ("before", "after", "adjacent", "offset")


# ----------------------------------------------------------------------- puzzle


class Puzzle(_Frozen):
    schema_version: Literal[1] = SCHEMA_VERSION
    id: Identifier
    title: Name | None = None
    # Category whose entities name the rows. Defaults to the first category.
    anchor: Identifier | None = None
    categories: tuple[Category, ...] = Field(min_length=2, max_length=MAX_CATEGORIES)
    constraints: tuple[Constraint, ...] = Field(default=(), max_length=MAX_CONSTRAINTS)

    @property
    def anchor_category(self) -> Category:
        if self.anchor is None:
            return self.categories[0]
        return next(c for c in self.categories if c.id == self.anchor)
