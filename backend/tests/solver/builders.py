"""Helpers for writing small test puzzles as plain dictionaries."""

from __future__ import annotations

from typing import Any


def category(cid: str, ids: list[str], ordered: bool = False) -> dict[str, Any]:
    return {
        "id": cid,
        "name": cid.capitalize(),
        "ordered": ordered,
        "entities": [{"id": e, "name": e.capitalize()} for e in ids],
    }


def puzzle(categories: list[dict[str, Any]], constraints: list[dict[str, Any]] | None = None,
           pid: str = "test", **extra: Any) -> dict[str, Any]:
    return {"id": pid, "categories": categories, "constraints": constraints or [], **extra}


def people_pets(constraints: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """3x2 grid: people a1,b1,c1 (rows) and pets cat,dog,fish."""
    return puzzle(
        [category("person", ["ann", "bo", "cy"]), category("pet", ["cat", "dog", "fish"])],
        constraints,
    )


def race(n: int = 4, constraints: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """n runners r0..r(n-1) (rows) and ordered places p0..p(n-1)."""
    return puzzle(
        [category("runner", [f"r{i}" for i in range(n)]),
         category("place", [f"p{i}" for i in range(n)], ordered=True)],
        constraints,
    )


def con(cid: str, ctype: str, **fields: Any) -> dict[str, Any]:
    return {"id": cid, "type": ctype, **fields}
