"""Hints grounded in the solver's own forced deductions.

A hint is the first trace entry that

* is a logical deduction (``source="propagation"``), not a search guess,
* was made at level 0, i.e. follows from the puzzle with no assumptions, and
* tells the player something they have not already recorded.

If no such entry exists (for example the remaining steps need case analysis
that only search performed), ``find_hint`` returns None instead of presenting
a guess as a deduction.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from solver.result import SolveResult, Status


@dataclass(frozen=True)
class KnownFacts:
    """What the player has already established.

    ``placed``: entity id -> row id the player has confirmed.
    ``ruled_out``: (entity id, row id) pairs the player has crossed out.
    """

    placed: Mapping[str, str] = field(default_factory=dict)
    ruled_out: Iterable[tuple[str, str]] = ()


@dataclass(frozen=True)
class Hint:
    kind: str                       # "elimination" or "assignment"
    entity: str
    row: str
    constraint_ids: tuple[str, ...]  # empty when the step combines earlier ones
    explanation: str
    step: int                       # trace step this hint comes from


def find_hint(result: SolveResult, known: KnownFacts | None = None) -> Hint | None:
    """Return the next justified deduction the player does not know yet."""
    if result.status is Status.INCONSISTENT:
        return None  # nothing meaningful can be deduced from a contradiction
    known = known or KnownFacts()
    placed = dict(known.placed)
    ruled_out = set(known.ruled_out)
    for entry in result.trace:
        if not entry.is_forced or entry.entity is None or entry.row is None:
            continue
        if entry.kind == "assignment":
            if placed.get(entry.entity) == entry.row:
                continue
        else:  # elimination
            if (entry.entity, entry.row) in ruled_out:
                continue
            if entry.entity in placed and placed[entry.entity] != entry.row:
                continue  # implied by a placement the player already made
        return Hint(entry.kind, entry.entity, entry.row, entry.constraint_ids, entry.explanation, entry.step)
    return None
