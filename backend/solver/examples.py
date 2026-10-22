"""Small example puzzles with known outcomes.

Each example's expected status (and solution, when unique) is checked by
``tests/solver/test_examples.py`` against both this solver and an independent
brute-force reference. Run ``python -m solver.examples`` to print outcomes.
"""

from __future__ import annotations

from typing import Any


def _cat(cid: str, name: str, names: list[str], ordered: bool = False) -> dict[str, Any]:
    return {
        "id": cid,
        "name": name,
        "ordered": ordered,
        "entities": [{"id": n.lower(), "name": n} for n in names],
    }


PEOPLE = _cat("person", "Person", ["Alice", "Bob", "Cara"])
PETS = _cat("pet", "Pet", ["Cat", "Dog", "Fish"])
DRINKS = _cat("drink", "Drink", ["Tea", "Coffee", "Juice"])

# 1. Uniquely solvable by propagation alone.
GARDEN_PARTY: dict[str, Any] = {
    "id": "garden-party",
    "title": "The Garden Party",
    "categories": [PEOPLE, PETS, DRINKS],
    "constraints": [
        {"id": "c1", "type": "different", "a": "alice", "b": "cat", "text": "Alice is allergic to cats."},
        {"id": "c2", "type": "same", "a": "bob", "b": "fish", "text": "Bob feeds his fish every morning."},
        {"id": "c3", "type": "same", "a": "cat", "b": "tea", "text": "The cat owner drinks tea."},
        {"id": "c4", "type": "different", "a": "alice", "b": "juice", "text": "Alice never drinks juice."},
    ],
}

# 2. Inconsistent: Cara must own the fish, but a clue forbids it.
BROKEN_ALIBI: dict[str, Any] = {
    "id": "broken-alibi",
    "title": "The Broken Alibi",
    "categories": [PEOPLE, PETS],
    "constraints": [
        {"id": "c1", "type": "same", "a": "alice", "b": "cat"},
        {"id": "c2", "type": "same", "a": "bob", "b": "dog"},
        {"id": "c3", "type": "different", "a": "cara", "b": "fish"},
    ],
}

# 3. Underspecified: four arrangements satisfy the single clue.
LOOSE_ENDS: dict[str, Any] = {
    "id": "loose-ends",
    "title": "Loose Ends",
    "categories": [PEOPLE, PETS],
    "constraints": [
        {"id": "c1", "type": "different", "a": "alice", "b": "cat"},
    ],
}

# 4. Ordering: who finished where in the race.
MIDNIGHT_RACE: dict[str, Any] = {
    "id": "midnight-race",
    "title": "The Midnight Race",
    "categories": [
        _cat("runner", "Runner", ["Ana", "Ben", "Cy", "Dee"]),
        _cat("place", "Place", ["First", "Second", "Third", "Fourth"], ordered=True),
    ],
    "constraints": [
        {"id": "c1", "type": "offset", "a": "ana", "b": "ben", "by": "place", "offset": 1,
         "text": "Ben crossed the line right after Ana."},
        {"id": "c2", "type": "different", "a": "cy", "b": "first", "text": "Cy did not win."},
        {"id": "c3", "type": "before", "a": "dee", "b": "cy", "by": "place", "text": "Dee beat Cy."},
        {"id": "c4", "type": "adjacent", "a": "dee", "b": "ana", "by": "place",
         "text": "Dee and Ana finished next to each other."},
    ],
}

# 5. Truth and lies: exactly one of three statements is true.
STOLEN_LOCKET: dict[str, Any] = {
    "id": "stolen-locket",
    "title": "The Stolen Locket",
    "categories": [
        _cat("suspect", "Suspect", ["Ava", "Ben", "Cal"]),
        _cat("role", "Role", ["Thief", "Lookout", "Bystander"]),
    ],
    "constraints": [
        {
            "id": "t1",
            "type": "truth_count",
            "text": "Exactly one of the three statements is true.",
            "min_true": 1,
            "max_true": 1,
            "statements": [
                {"id": "s1", "speaker": "ava", "text": "Ben is the thief.",
                 "claim": {"type": "same", "a": "ben", "b": "thief"}},
                {"id": "s2", "speaker": "ben", "text": "I am not the thief.",
                 "claim": {"type": "different", "a": "ben", "b": "thief"}},
                {"id": "s3", "speaker": "cal", "text": "Ava is not the thief.",
                 "claim": {"type": "different", "a": "ava", "b": "thief"}},
            ],
        },
        {"id": "c2", "type": "different", "a": "cal", "b": "lookout", "text": "Cal was not the lookout."},
    ],
}

# Expected outcomes. Solutions are given as entity -> row (anchor entity).
EXPECTED: dict[str, dict[str, Any]] = {
    "garden-party": {
        "status": "UNIQUE",
        "solution": {"alice": "alice", "bob": "bob", "cara": "cara",
                     "dog": "alice", "fish": "bob", "cat": "cara",
                     "coffee": "alice", "juice": "bob", "tea": "cara"},
    },
    "broken-alibi": {"status": "INCONSISTENT"},
    "loose-ends": {"status": "MULTIPLE", "total_solutions": 4},
    "midnight-race": {
        "status": "UNIQUE",
        # Dee 1st, Ana 2nd, Ben 3rd, Cy 4th.
        "solution": {"ana": "ana", "ben": "ben", "cy": "cy", "dee": "dee",
                     "first": "dee", "second": "ana", "third": "ben", "fourth": "cy"},
    },
    "stolen-locket": {
        "status": "UNIQUE",
        # Ava is the thief; Ben the lookout; Cal the bystander.
        "solution": {"ava": "ava", "ben": "ben", "cal": "cal",
                     "thief": "ava", "lookout": "ben", "bystander": "cal"},
    },
}

ALL_EXAMPLES: tuple[dict[str, Any], ...] = (GARDEN_PARTY, BROKEN_ALIBI, LOOSE_ENDS, MIDNIGHT_RACE, STOLEN_LOCKET)


def main() -> None:
    from solver import solve

    for puzzle in ALL_EXAMPLES:
        result = solve(puzzle)
        expected = EXPECTED[puzzle["id"]]["status"]
        mark = "ok" if result.status.value == expected else "MISMATCH"
        print(f"{puzzle['id']:<15} {result.status.value:<13} expected {expected:<13} {mark}  "
              f"(nodes={result.stats.nodes}, backtracks={result.stats.backtracks})")
        if result.solution:
            for row, cells in result.solution.rows.items():
                print(f"    {row:<8} " + ", ".join(f"{k}={v}" for k, v in cells.items()))


if __name__ == "__main__":
    main()
