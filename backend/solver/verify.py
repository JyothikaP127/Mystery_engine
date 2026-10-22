"""Independent solution checking.

This module evaluates a complete assignment directly against the puzzle
definition. It deliberately shares no code with propagation or search, so a
bug there cannot make an invalid solution look valid.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from solver.model import (
    AdjacentClaim,
    AfterClaim,
    AndClaim,
    BeforeClaim,
    Claim,
    DifferentClaim,
    IffClaim,
    NotClaim,
    OffsetClaim,
    OrClaim,
    Puzzle,
    SameClaim,
)
from solver.validation import parse_puzzle


@dataclass(frozen=True)
class VerificationResult:
    valid: bool
    violations: tuple[str, ...]
    # Ids of the puzzle constraints the assignment breaks. Empty when the
    # assignment is structurally invalid (those problems are in violations).
    failed_constraint_ids: tuple[str, ...] = ()


class _Evaluator:
    def __init__(self, puzzle: Puzzle, assignment: Mapping[str, str]):
        self.puzzle = puzzle
        self.row_of = assignment
        self.categories = {c.id: c for c in puzzle.categories}

    def position(self, entity: str, by: str) -> int:
        """0-based position, in ordered category ``by``, of ``entity``'s row."""
        row = self.row_of[entity]
        for index, member in enumerate(self.categories[by].entities):
            if self.row_of[member.id] == row:
                return index
        raise LookupError(f"no {by} entity in row {row}")  # impossible after structure check

    def order(self, kind: str, a: str, b: str, by: str, offset: int = 0) -> bool:
        pa, pb = self.position(a, by), self.position(b, by)
        if kind == "before":
            return pa < pb
        if kind == "after":
            return pa > pb
        if kind == "adjacent":
            return abs(pa - pb) == 1
        if kind == "offset":
            return pb - pa == offset
        raise ValueError(kind)

    def claim(self, c: Claim) -> bool:
        if isinstance(c, SameClaim):
            return self.row_of[c.a] == self.row_of[c.b]
        if isinstance(c, DifferentClaim):
            return self.row_of[c.a] != self.row_of[c.b]
        if isinstance(c, (BeforeClaim, AfterClaim, AdjacentClaim)):
            return self.order(c.type, c.a, c.b, c.by)
        if isinstance(c, OffsetClaim):
            return self.order("offset", c.a, c.b, c.by, c.offset)
        if isinstance(c, NotClaim):
            return not self.claim(c.claim)
        if isinstance(c, AndClaim):
            return all(self.claim(x) for x in c.claims)
        if isinstance(c, OrClaim):
            return any(self.claim(x) for x in c.claims)
        if isinstance(c, IffClaim):
            return self.claim(c.left) == self.claim(c.right)
        raise TypeError(f"unsupported claim {type(c).__name__}")

    def constraint(self, c) -> bool:
        t = c.type
        if t == "same":
            return self.row_of[c.a] == self.row_of[c.b]
        if t == "different":
            return self.row_of[c.a] != self.row_of[c.b]
        if t == "fixed":
            return self.row_of[c.entity] == c.row
        if t == "excluded":
            return self.row_of[c.entity] != c.row
        if t == "all_different":
            rows = [self.row_of[e] for e in c.entities]
            return len(set(rows)) == len(rows)
        if t in ("before", "after", "adjacent"):
            return self.order(t, c.a, c.b, c.by)
        if t == "offset":
            return self.order("offset", c.a, c.b, c.by, c.offset)
        if t == "claim":
            return self.claim(c.claim)
        if t == "truth_count":
            true_count = sum(self.claim(s.claim) for s in c.statements)
            return c.min_true <= true_count <= c.max_true
        raise TypeError(f"unsupported constraint type {t!r}")


def verify_solution(puzzle: Puzzle | Mapping, assignment: Mapping[str, str]) -> VerificationResult:
    """Check that ``assignment`` (entity id -> row id) solves ``puzzle``.

    Checks, in order: every entity has a valid row, anchor entities sit in
    their own rows, every row holds exactly one entity per category, and every
    constraint is satisfied.
    """
    return check_assignment(parse_puzzle(puzzle), assignment)


def check_assignment(puzzle: Puzzle, assignment: Mapping[str, str]) -> VerificationResult:
    """Like ``verify_solution`` for a puzzle that has already been validated."""
    anchor = puzzle.anchor_category
    rows = [e.id for e in anchor.entities]
    row_set = set(rows)
    violations: list[str] = []

    all_entities = [e.id for c in puzzle.categories for e in c.entities]
    for ent in all_entities:
        if ent not in assignment:
            violations.append(f"{ent} has no row")
        elif assignment[ent] not in row_set:
            violations.append(f"{ent} is in unknown row {assignment[ent]!r}")
    extra = set(assignment) - set(all_entities)
    if extra:
        violations.append(f"unknown entities in assignment: {sorted(extra)}")
    if violations:
        return VerificationResult(False, tuple(violations))

    for ent in anchor.entities:
        if assignment[ent.id] != ent.id:
            violations.append(f"anchor entity {ent.id} must be in its own row")
    for cat in puzzle.categories:
        used = [assignment[e.id] for e in cat.entities]
        if sorted(used) != sorted(rows):
            violations.append(f"category {cat.id} does not have exactly one entity per row")
    if violations:
        return VerificationResult(False, tuple(violations))

    evaluator = _Evaluator(puzzle, assignment)
    failed = [c.id for c in puzzle.constraints if not evaluator.constraint(c)]
    violations = [f"constraint {cid} is not satisfied" for cid in failed]
    return VerificationResult(not violations, tuple(violations), tuple(failed))
