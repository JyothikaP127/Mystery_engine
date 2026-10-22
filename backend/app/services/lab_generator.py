"""Generate candidate puzzles with the real solver.

Algorithm (bounded and reproducible for a given seed):

1. Build a small grid from fixed vocabulary (3-5 entities, 2-4 categories,
   optionally one ordered category).
2. Plant a random answer: a permutation of rows for each category.
3. Build candidate clues that are TRUE of that answer: "same", "different",
   and (with an ordered category) "before" / "adjacent" / "offset".
4. Add candidates until the solver proves the clue set UNIQUE (exhaustive).
5. Try removing each clue once, in random order. After every removal the
   solver re-checks the puzzle; the removal is kept only if the result is
   still a proven UNIQUE. A MULTIPLE result means the clue is needed; an
   UNVERIFIED result (limit hit) also keeps the clue and means minimality
   cannot be claimed.
6. Re-check the final puzzle, and check the planted answer with the
   independent verifier.

Removing a clue can only add solutions, so a clue proven necessary stays
necessary as others are removed; one pass with conclusive checks therefore
gives a minimal clue set. The result is a draft, never published.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any

from app.core.errors import AppError
from app.schemas.lab import GenerateRequest, GenerationReport, LabDraftContent
from solver import SolverLimits, Status, solve, verify_solution

# Per-check limits (small puzzles solve in milliseconds) and overall budgets.
CHECK_LIMITS = SolverLimits(max_solutions=2, max_nodes=50_000, max_time_ms=3_000, max_trace_entries=0)
MAX_ATTEMPTS = 3
MAX_SOLVER_CALLS = 400
TIME_BUDGET_S = 25.0

ANCHOR = ("guest", "Guest", ["Avery", "Blake", "Casey", "Devon", "Emery"])
POOLS = [
    ("pet", "Pet", ["Cat", "Dog", "Fish", "Parrot", "Rabbit"]),
    ("drink", "Drink", ["Tea", "Coffee", "Juice", "Cocoa", "Water"]),
    ("hat", "Hat", ["Red hat", "Blue hat", "Green hat", "Yellow hat", "White hat"]),
]
ORDERED = ("place", "Finish", ["1st", "2nd", "3rd", "4th", "5th"])


@dataclass
class _Budget:
    deadline: float
    calls: int = 0

    def check(self, constraints, categories) -> Status:
        if self.calls >= MAX_SOLVER_CALLS or time.monotonic() >= self.deadline:
            raise TimeoutError
        self.calls += 1
        return solve({"id": "candidate", "categories": categories, "constraints": constraints}, CHECK_LIMITS).status


def _ident(prefix: str, name: str) -> str:
    return f"{prefix}-{name.lower().replace(' ', '-')}"


def _categories(req: GenerateRequest, rng: random.Random) -> list[dict[str, Any]]:
    def cat(spec, ordered=False):
        cid, name, names = spec
        return {"id": cid, "name": name, "ordered": ordered,
                "entities": [{"id": _ident(cid, n), "name": n} for n in names[: req.size]]}

    others = rng.sample(POOLS, req.categories - 1 - (1 if req.ordered else 0))
    cats = [cat(ANCHOR)] + [cat(p) for p in others]
    if req.ordered:
        cats.append(cat(ORDERED, ordered=True))
    return cats


def _candidates(cats, rows_of, rng: random.Random) -> list[dict[str, Any]]:
    """Clues that are true of the planted answer, worded through the rows
    ("the guest with the Cat") so each sentence says exactly what its
    constraint says."""
    anchor = cats[0]
    person = anchor["name"].lower()
    anchor_ids = {e["id"] for e in anchor["entities"]}
    names = {e["id"]: e["name"] for c in cats for e in c["entities"]}
    cat_of = {e["id"]: c["id"] for c in cats for e in c["entities"]}
    ordered_ids = {c["id"] for c in cats if c["ordered"]}
    entities = [e["id"] for c in cats for e in c["entities"]]
    ordered = next((c for c in cats if c["ordered"]), None)

    def desc(e: str) -> str:
        if e in anchor_ids:
            return names[e]
        if cat_of[e] in ordered_ids:
            return f"the {person} in {names[e]} place"
        return f"the {person} with the {names[e]}"

    def cap(text: str) -> str:
        return text[:1].upper() + text[1:]

    out: list[dict[str, Any]] = []
    for i, a in enumerate(entities):
        for b in entities[i + 1:]:
            if cat_of[a] == cat_of[b]:
                continue
            # Put a row name (anchor entity) first when there is one, for natural wording.
            x, y = (b, a) if b in anchor_ids else (a, b)
            joiner = "is" if x in anchor_ids else "is also"
            if rows_of[x] == rows_of[y]:
                out.append({"type": "same", "a": x, "b": y, "_text": f"{cap(desc(x))} {joiner} {desc(y)}."})
            else:
                out.append({"type": "different", "a": x, "b": y, "_text": f"{cap(desc(x))} is not {desc(y)}."})

    if ordered:
        position = {}
        for rank, e in enumerate(ordered["entities"]):
            position[rows_of[e["id"]]] = rank
        movers = [e for e in entities if cat_of[e] != ordered["id"]]
        label = ordered["name"].lower()
        for a in movers:
            for b in movers:
                if a == b or cat_of[a] != cat_of[b]:
                    continue
                pa, pb = position[rows_of[a]], position[rows_of[b]]
                by = ordered["id"]
                if pa < pb:
                    out.append({"type": "before", "a": a, "b": b, "by": by,
                                "_text": f"{cap(desc(a))} came before {desc(b)} in the {label}."})
                if pb - pa == 1:
                    out.append({"type": "offset", "a": a, "b": b, "by": by, "offset": 1,
                                "_text": f"{cap(desc(b))} came immediately after {desc(a)} in the {label}."})
                if abs(pa - pb) == 1 and a < b:
                    out.append({"type": "adjacent", "a": a, "b": b, "by": by,
                                "_text": f"{cap(desc(a))} and {desc(b)} were next to each other in the {label}."})
    # Favour informative variety: "same" clues give answers away, so they go last.
    rng.shuffle(out)
    out.sort(key=lambda c: c["type"] == "same")
    return out


def _one_attempt(req: GenerateRequest, rng: random.Random, budget: _Budget, notes: list[str]):
    cats = _categories(req, rng)
    rows = [e["id"] for e in cats[0]["entities"]]
    rows_of = {r: r for r in rows}
    for c in cats[1:]:
        for e, r in zip(c["entities"], rng.sample(rows, len(rows))):
            rows_of[e["id"]] = r
    candidates = _candidates(cats, rows_of, rng)

    def constraints(items):
        return [{k: v for k, v in item.items() if k != "_text"} | {"id": f"k{i + 1}"} for i, item in enumerate(items)]

    # Grow until unique.
    chosen: list[dict[str, Any]] = []
    step = max(2, len(rows))
    for i in range(0, len(candidates), step):
        chosen = candidates[: i + step]
        if budget.check(constraints(chosen), cats) is Status.UNIQUE:
            break
    else:
        return None

    # Remove clues one at a time, re-checking after every removal.
    minimal = True
    order = list(range(len(chosen)))
    rng.shuffle(order)
    keep = [True] * len(chosen)
    for idx in order:
        keep[idx] = False
        status = budget.check(constraints([c for c, k in zip(chosen, keep) if k]), cats)
        if status is Status.UNIQUE:
            continue  # removal kept: still proven unique
        keep[idx] = True  # needed (MULTIPLE) or not provably removable (UNVERIFIED)
        if status is Status.UNVERIFIED:
            minimal = False
    final = [c for c, k in zip(chosen, keep) if k]

    # Final checks: proven unique, and the planted answer satisfies every clue.
    if budget.check(constraints(final), cats) is not Status.UNIQUE:
        return None
    definition = {"id": "candidate", "categories": cats, "constraints": constraints(final)}
    if not verify_solution(definition, rows_of).valid:
        notes.append("planted answer failed verification")
        return None
    if not minimal:
        notes.append("A removal check hit a solver limit, so minimality is not claimed.")
    return cats, final, len(candidates), minimal


def generate(req: GenerateRequest) -> tuple[LabDraftContent, GenerationReport]:
    seed = req.seed if req.seed is not None else random.SystemRandom().randrange(2**31)
    rng = random.Random(seed)
    start = time.monotonic()
    budget = _Budget(deadline=start + TIME_BUDGET_S)
    notes: list[str] = []
    result = None
    attempts = 0
    try:
        while attempts < MAX_ATTEMPTS and result is None:
            attempts += 1
            result = _one_attempt(req, rng, budget, notes)
    except TimeoutError:
        result = None
        notes.append("The generation time or solver-call budget ran out.")
    if result is None:
        raise AppError(422, "generation_failed",
                       "No proven-unique puzzle could be generated within the limits. Try again or choose a smaller size.",
                       {"seed": seed, "attempts": attempts, "notes": notes})

    cats, final, candidate_count, minimal = result
    clues = [{"id": f"clue-{i + 1}", "text": c["_text"],
              "constraints": [{k: v for k, v in c.items() if k != "_text"} | {"id": f"k{i + 1}"}]}
             for i, c in enumerate(final)]
    content = LabDraftContent.model_validate({
        "title": f"Generated puzzle {seed}",
        "slug": f"generated-{seed}",
        "summary": "",  # the author writes this; publishing is blocked until they do
        "instructions": ("Each guest is paired with exactly one item from every category, and no two guests share "
                         "an item. Use the clues to work out every pairing."),
        "difficulty": "easy" if req.size <= 3 else ("medium" if req.size == 4 else "hard"),
        "puzzle_type": "ordering" if req.ordered else "grid",
        "categories": cats,
        "clues": clues,
    })
    report = GenerationReport(
        seed=seed, attempts=attempts, candidate_clues=candidate_count, final_clues=len(final),
        solver_calls=budget.calls, elapsed_ms=round((time.monotonic() - start) * 1000, 1), minimal=minimal,
        notes=notes,
    )
    return content, report
