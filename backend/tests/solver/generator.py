"""Seeded random generator of small puzzles (all constraint and claim types)."""

from __future__ import annotations

import random
from typing import Any

from tests.solver.builders import category, puzzle

ORDER_KINDS = ("before", "after", "adjacent", "offset")


class PuzzleGenerator:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)

    def build(self) -> dict[str, Any]:
        rng = self.rng
        n = rng.randint(2, 4)
        n_cats = rng.randint(2, 3)
        cats = []
        for ci in range(n_cats):
            ordered = rng.random() < 0.5
            cats.append(category(f"k{ci}", [f"e{ci}_{i}" for i in range(n)], ordered=ordered))
        if not any(c["ordered"] for c in cats):
            cats[-1]["ordered"] = True
        self.cats = cats
        self.n = n
        self.entities = [e["id"] for c in cats for e in c["entities"]]
        self.cat_of = {e["id"]: c["id"] for c in cats for e in c["entities"]}
        self.ordered = [c["id"] for c in cats if c["ordered"]]
        self.rows = [e["id"] for e in cats[0]["entities"]]

        constraints = []
        for i in range(rng.randint(0, 5)):
            constraints.append({"id": f"c{i}", **self.constraint()})
        return puzzle(cats, constraints, pid=f"rand{rng.randint(0, 10**6)}")

    # -- pieces

    def pair(self, cross_category: bool = False) -> tuple[str, str]:
        while True:
            a, b = self.rng.sample(self.entities, 2)
            if not cross_category or self.cat_of[a] != self.cat_of[b]:
                return a, b

    def order(self) -> dict[str, Any]:
        rng = self.rng
        kind = rng.choice(ORDER_KINDS)
        a, b = self.pair()
        item = {"type": kind, "a": a, "b": b, "by": rng.choice(self.ordered)}
        if kind == "offset":
            item["offset"] = rng.choice([k for k in range(-(self.n - 1), self.n) if k != 0])
        return item

    def atom(self) -> dict[str, Any]:
        rng = self.rng
        roll = rng.random()
        if roll < 0.35:
            a, b = self.pair()  # may be same-category: allowed inside claims
            return {"type": "same", "a": a, "b": b}
        if roll < 0.6:
            a, b = self.pair()
            return {"type": "different", "a": a, "b": b}
        return self.order()

    def claim(self, depth: int = 0) -> dict[str, Any]:
        rng = self.rng
        if depth >= 2 or rng.random() < 0.5:
            return self.atom()
        kind = rng.choice(["not", "and", "or", "iff"])
        if kind == "not":
            return {"type": "not", "claim": self.claim(depth + 1)}
        if kind == "iff":
            return {"type": "iff", "left": self.claim(depth + 1), "right": self.claim(depth + 1)}
        return {"type": kind, "claims": [self.claim(depth + 1) for _ in range(rng.randint(2, 3))]}

    def constraint(self) -> dict[str, Any]:
        rng = self.rng
        kind = rng.choice(["same", "different", "fixed", "excluded", "all_different",
                           "order", "order", "claim", "truth_count"])
        if kind == "same":
            a, b = self.pair(cross_category=True)
            return {"type": "same", "a": a, "b": b}
        if kind == "different":
            a, b = self.pair()
            return {"type": "different", "a": a, "b": b}
        if kind in ("fixed", "excluded"):
            non_anchor = [e for e in self.entities if self.cat_of[e] != self.cats[0]["id"]]
            return {"type": kind, "entity": rng.choice(non_anchor), "row": rng.choice(self.rows)}
        if kind == "all_different":
            return {"type": "all_different", "entities": rng.sample(self.entities, rng.randint(2, min(4, len(self.entities))))}
        if kind == "order":
            return self.order()
        if kind == "claim":
            return {"type": "claim", "claim": self.claim()}
        m = rng.randint(1, 3)
        low = rng.randint(0, m)
        high = rng.randint(low, m)
        return {
            "type": "truth_count", "min_true": low, "max_true": high,
            "statements": [{"id": f"s{j}", "claim": self.claim()} for j in range(m)],
        }


def random_puzzles(count: int, seed: int = 0) -> list[dict[str, Any]]:
    gen = PuzzleGenerator(seed)
    return [gen.build() for _ in range(count)]
