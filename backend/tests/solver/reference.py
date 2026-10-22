"""Independent brute-force reference solver, for tests only.

It reads the raw puzzle *dictionary* and enumerates every arrangement
(one permutation per non-anchor category), checking each constraint with its
own implementation of the documented semantics. It imports nothing from the
``solver`` package, so it shares no search, propagation, or checking code
with the production solver. Only use it on small puzzles.
"""

from __future__ import annotations

from itertools import permutations, product
from typing import Any


def _holds_order(kind: str, pa: int, pb: int, offset: int = 0) -> bool:
    return {
        "before": pa < pb,
        "after": pa > pb,
        "adjacent": abs(pa - pb) == 1,
        "offset": pb - pa == offset,
    }[kind]


class _World:
    def __init__(self, puzzle: dict[str, Any], row_of: dict[str, str]):
        self.cats = {c["id"]: [e["id"] for e in c["entities"]] for c in puzzle["categories"]}
        self.row_of = row_of

    def pos(self, entity: str, by: str) -> int:
        row = self.row_of[entity]
        return next(i for i, e in enumerate(self.cats[by]) if self.row_of[e] == row)

    def claim(self, c: dict[str, Any]) -> bool:
        t = c["type"]
        if t == "same":
            return self.row_of[c["a"]] == self.row_of[c["b"]]
        if t == "different":
            return self.row_of[c["a"]] != self.row_of[c["b"]]
        if t in ("before", "after", "adjacent", "offset"):
            return _holds_order(t, self.pos(c["a"], c["by"]), self.pos(c["b"], c["by"]), c.get("offset", 0))
        if t == "not":
            return not self.claim(c["claim"])
        if t == "and":
            return all(self.claim(x) for x in c["claims"])
        if t == "or":
            return any(self.claim(x) for x in c["claims"])
        if t == "iff":
            return self.claim(c["left"]) == self.claim(c["right"])
        raise ValueError(t)

    def constraint(self, c: dict[str, Any]) -> bool:
        t = c["type"]
        if t in ("same", "different", "before", "after", "adjacent", "offset"):
            return self.claim(c)
        if t == "fixed":
            return self.row_of[c["entity"]] == c["row"]
        if t == "excluded":
            return self.row_of[c["entity"]] != c["row"]
        if t == "all_different":
            rows = [self.row_of[e] for e in c["entities"]]
            return len(rows) == len(set(rows))
        if t == "claim":
            return self.claim(c["claim"])
        if t == "truth_count":
            n = sum(self.claim(s["claim"]) for s in c["statements"])
            return c["min_true"] <= n <= c["max_true"]
        raise ValueError(t)


def brute_force_solutions(puzzle: dict[str, Any]) -> list[dict[str, str]]:
    """Every solution, as entity id -> row id, in a canonical order."""
    categories = puzzle["categories"]
    anchor_id = puzzle.get("anchor") or categories[0]["id"]
    anchor = next(c for c in categories if c["id"] == anchor_id)
    rows = [e["id"] for e in anchor["entities"]]
    others = [c for c in categories if c["id"] != anchor_id]

    solutions = []
    for perms in product(*(permutations(rows) for _ in others)):
        row_of = {r: r for r in rows}
        for cat, perm in zip(others, perms):
            for entity, row in zip(cat["entities"], perm):
                row_of[entity["id"]] = row
        world = _World(puzzle, row_of)
        if all(world.constraint(c) for c in puzzle.get("constraints", [])):
            solutions.append(row_of)
    return sorted(solutions, key=lambda s: sorted(s.items()))
