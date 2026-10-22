"""Puzzle validation: structural (schema) checks plus semantic checks.

``validate_puzzle`` never raises for bad input; it returns a list of
``ValidationIssue`` objects. ``parse_puzzle`` raises ``PuzzleValidationError``
(carrying the same issues) so callers can fail fast.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import pydantic

from solver.model import (
    CLAIM_TYPES,
    CONSTRAINT_TYPES,
    MAX_CLAIM_DEPTH,
    MAX_CLAIM_NODES,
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


@dataclass(frozen=True)
class ValidationIssue:
    """One problem with a puzzle definition.

    ``path`` points at the offending field, e.g. ``constraints[3].b``.
    """

    path: str
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.path or '<puzzle>'}: {self.message}"


class PuzzleValidationError(ValueError):
    def __init__(self, issues: list[ValidationIssue]):
        self.issues = issues
        summary = "; ".join(str(i) for i in issues[:5])
        more = f" (+{len(issues) - 5} more)" if len(issues) > 5 else ""
        super().__init__(f"Invalid puzzle: {summary}{more}")


# --------------------------------------------------------------- schema errors


# Pydantic puts a discriminated union's tag (e.g. "same") into error
# locations right after a union-valued field or list item. The tag is not a
# real field, so it is dropped from the reported path.
def _format_loc(loc: Iterable[Any]) -> str:
    path = ""
    last_field: str | None = None
    expect_tag = False
    for part in loc:
        if isinstance(part, int):
            path += f"[{part}]"
            expect_tag = last_field in ("constraints", "claims")
            continue
        if expect_tag and (part in CONSTRAINT_TYPES or part in CLAIM_TYPES):
            expect_tag = False
            continue
        path += f".{part}" if path else str(part)
        last_field = part
        expect_tag = part in ("claim", "left", "right")
    return path


def _schema_issues(error: pydantic.ValidationError) -> list[ValidationIssue]:
    issues = []
    for err in error.errors(include_url=False):
        path = _format_loc(err["loc"])
        kind = err["type"]
        if kind == "union_tag_invalid":
            tag = (err.get("ctx") or {}).get("tag")
            allowed = CLAIM_TYPES if ".claim" in path or "claims" in path else CONSTRAINT_TYPES
            issues.append(
                ValidationIssue(
                    path, "unsupported_type",
                    f"Unsupported type {tag!r}. Supported types: {', '.join(allowed)}.",
                )
            )
        elif kind == "union_tag_not_found":
            issues.append(ValidationIssue(path, "missing_type", "Missing the 'type' field."))
        elif kind == "extra_forbidden":
            issues.append(ValidationIssue(path, "unknown_field", "Unknown field."))
        elif kind == "missing":
            issues.append(ValidationIssue(path, "missing_field", "This field is required."))
        else:
            issues.append(ValidationIssue(path, kind, err["msg"]))
    return issues


# ------------------------------------------------------------- semantic checks


def _walk_claim(claim: Claim, path: str, depth: int = 1) -> Iterator[tuple[Claim, str, int]]:
    yield claim, path, depth
    if isinstance(claim, NotClaim):
        yield from _walk_claim(claim.claim, f"{path}.claim", depth + 1)
    elif isinstance(claim, (AndClaim, OrClaim)):
        for i, child in enumerate(claim.claims):
            yield from _walk_claim(child, f"{path}.claims[{i}]", depth + 1)
    elif isinstance(claim, IffClaim):
        yield from _walk_claim(claim.left, f"{path}.left", depth + 1)
        yield from _walk_claim(claim.right, f"{path}.right", depth + 1)


class _Checker:
    def __init__(self, puzzle: Puzzle):
        self.p = puzzle
        self.issues: list[ValidationIssue] = []
        self.entity_category: dict[str, str] = {}
        self.categories = {c.id: c for c in puzzle.categories}

    def add(self, path: str, code: str, message: str) -> None:
        self.issues.append(ValidationIssue(path, code, message))

    def run(self) -> list[ValidationIssue]:
        self.check_categories()
        if self.issues:
            return self.issues  # references cannot be checked reliably
        self.check_constraints()
        return self.issues

    def check_categories(self) -> None:
        seen_categories: set[str] = set()
        for ci, cat in enumerate(self.p.categories):
            if cat.id in seen_categories:
                self.add(f"categories[{ci}].id", "duplicate_id", f"Duplicate category id {cat.id!r}.")
            seen_categories.add(cat.id)
            for ei, ent in enumerate(cat.entities):
                if ent.id in self.entity_category or ent.id in seen_categories:
                    self.add(
                        f"categories[{ci}].entities[{ei}].id", "duplicate_id",
                        f"Duplicate id {ent.id!r}. Entity ids must be unique across the whole puzzle.",
                    )
                else:
                    self.entity_category[ent.id] = cat.id
        sizes = {len(c.entities) for c in self.p.categories}
        if len(sizes) > 1:
            detail = ", ".join(f"{c.id}={len(c.entities)}" for c in self.p.categories)
            self.add("categories", "unequal_sizes", f"All categories must have the same number of entities ({detail}).")
        if self.p.anchor is not None and self.p.anchor not in self.categories:
            self.add("anchor", "unknown_category", f"Unknown anchor category {self.p.anchor!r}.")

    # -- references

    def entity(self, path: str, ident: str) -> bool:
        if ident not in self.entity_category:
            if ident in self.categories:
                self.add(path, "not_an_entity", f"{ident!r} is a category, not an entity.")
            else:
                self.add(path, "unknown_entity", f"Unknown entity {ident!r}.")
            return False
        return True

    def ordered_category(self, path: str, ident: str) -> bool:
        cat = self.categories.get(ident)
        if cat is None:
            self.add(path, "unknown_category", f"Unknown category {ident!r}.")
            return False
        if not cat.ordered:
            self.add(path, "category_not_ordered", f"Category {ident!r} is not ordered, so it cannot be used for ordering.")
            return False
        return True

    def pair(self, path: str, a: str, b: str) -> bool:
        ok = self.entity(f"{path}.a", a) & self.entity(f"{path}.b", b)
        if ok and a == b:
            self.add(path, "self_reference", f"A constraint cannot relate {a!r} to itself.")
            return False
        return ok

    def order_params(self, path: str, item: Any) -> None:
        if not self.pair(path, item.a, item.b) or not self.ordered_category(f"{path}.by", item.by):
            return
        if item.type == "offset":
            n = len(self.categories[item.by].entities)
            if item.offset == 0 or abs(item.offset) >= n:
                self.add(
                    f"{path}.offset", "invalid_offset",
                    f"Offset must be non-zero and between -{n - 1} and {n - 1} for category {item.by!r}.",
                )

    # -- constraints

    def check_constraints(self) -> None:
        anchor = self.p.anchor_category
        anchor_ids = {e.id for e in anchor.entities}
        seen: set[str] = set()
        for i, c in enumerate(self.p.constraints):
            path = f"constraints[{i}]"
            if c.id in seen:
                self.add(f"{path}.id", "duplicate_id", f"Duplicate constraint id {c.id!r}.")
            seen.add(c.id)

            if c.type in ("same", "different"):
                if self.pair(path, c.a, c.b) and c.type == "same":
                    if self.entity_category[c.a] == self.entity_category[c.b]:
                        self.add(
                            path, "impossible_same",
                            f"{c.a!r} and {c.b!r} are in the same category, so they can never share a row.",
                        )
            elif c.type in ("fixed", "excluded"):
                if self.entity(f"{path}.entity", c.entity) and self.entity_category[c.entity] == anchor.id:
                    self.add(
                        f"{path}.entity", "anchor_entity",
                        f"{c.entity!r} belongs to the anchor category {anchor.id!r}, whose rows are fixed.",
                    )
                if c.row not in anchor_ids:
                    self.add(
                        f"{path}.row", "unknown_row",
                        f"{c.row!r} is not a row. Rows are the entities of the anchor category {anchor.id!r}.",
                    )
            elif c.type == "all_different":
                for j, ent in enumerate(c.entities):
                    self.entity(f"{path}.entities[{j}]", ent)
                if len(set(c.entities)) != len(c.entities):
                    self.add(f"{path}.entities", "duplicate_reference", "Each entity may be listed only once.")
            elif c.type in ("before", "after", "adjacent", "offset"):
                self.order_params(path, c)
            elif c.type == "claim":
                self.check_claim(f"{path}.claim", c.claim)
            elif c.type == "truth_count":
                m = len(c.statements)
                if c.min_true > c.max_true:
                    self.add(path, "invalid_count", "min_true cannot be greater than max_true.")
                if c.max_true > m:
                    self.add(f"{path}.max_true", "invalid_count", f"max_true cannot exceed the number of statements ({m}).")
                seen_statements: set[str] = set()
                for j, st in enumerate(c.statements):
                    spath = f"{path}.statements[{j}]"
                    if st.id in seen_statements:
                        self.add(f"{spath}.id", "duplicate_id", f"Duplicate statement id {st.id!r}.")
                    seen_statements.add(st.id)
                    if st.speaker is not None:
                        self.entity(f"{spath}.speaker", st.speaker)
                    self.check_claim(f"{spath}.claim", st.claim)

    def check_claim(self, path: str, claim: Claim) -> None:
        nodes = 0
        for node, npath, depth in _walk_claim(claim, path):
            nodes += 1
            if depth > MAX_CLAIM_DEPTH:
                self.add(npath, "claim_too_deep", f"Claims may be nested at most {MAX_CLAIM_DEPTH} levels deep.")
                return
            if isinstance(node, (SameClaim, DifferentClaim)):
                # Inside a claim, an impossible "same" is allowed: a lie may
                # state something that can never be true.
                self.pair(npath, node.a, node.b)
            elif isinstance(node, (BeforeClaim, AfterClaim, AdjacentClaim, OffsetClaim)):
                self.order_params(npath, node)
        if nodes > MAX_CLAIM_NODES:
            self.add(path, "claim_too_large", f"A claim may contain at most {MAX_CLAIM_NODES} parts.")


def validate_puzzle(data: Puzzle | Mapping[str, Any]) -> list[ValidationIssue]:
    """Return every problem found in ``data`` (an empty list means valid)."""
    if isinstance(data, Puzzle):
        puzzle = data
    else:
        if not isinstance(data, Mapping):
            return [ValidationIssue("", "invalid_type", "A puzzle definition must be a JSON object.")]
        try:
            puzzle = Puzzle.model_validate(data)
        except pydantic.ValidationError as exc:
            return _schema_issues(exc)
    return _Checker(puzzle).run()


def parse_puzzle(data: Puzzle | Mapping[str, Any]) -> Puzzle:
    """Validate ``data`` and return a ``Puzzle``, or raise ``PuzzleValidationError``."""
    issues = validate_puzzle(data)
    if issues:
        raise PuzzleValidationError(issues)
    return data if isinstance(data, Puzzle) else Puzzle.model_validate(data)
