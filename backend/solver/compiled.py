"""A validated puzzle turned into fast integer indexes.

Every entity becomes a *variable* whose value is a row index. Domains are
stored as bitmasks: bit ``r`` set means "this entity may still be in row r".
"""

from __future__ import annotations

from dataclasses import dataclass

from solver.model import Puzzle


@dataclass(frozen=True)
class CompiledPuzzle:
    puzzle: Puzzle
    n: int                               # rows (= entities per category)
    row_ids: tuple[str, ...]             # anchor entity id of each row
    row_names: tuple[str, ...]
    var_ids: tuple[str, ...]             # entity id of each variable
    var_names: tuple[str, ...]
    var_category: tuple[int, ...]        # category index of each variable
    var_rank: tuple[int, ...]            # position of the entity within its category
    index: dict[str, int]                # entity id -> variable
    category_ids: tuple[str, ...]
    category_names: tuple[str, ...]
    category_vars: tuple[tuple[int, ...], ...]
    category_ordered: tuple[bool, ...]
    category_index: dict[str, int]
    anchor: int                          # category index of the anchor

    @property
    def full_mask(self) -> int:
        return (1 << self.n) - 1

    def initial_domains(self) -> list[int]:
        """Anchor entities are fixed to their own rows; all others are open."""
        domains = [self.full_mask] * len(self.var_ids)
        for row, var in enumerate(self.category_vars[self.anchor]):
            domains[var] = 1 << row
        return domains


def compile_puzzle(puzzle: Puzzle) -> CompiledPuzzle:
    """Build indexes for an already-validated puzzle."""
    anchor_cat = puzzle.anchor_category
    var_ids: list[str] = []
    var_names: list[str] = []
    var_category: list[int] = []
    var_rank: list[int] = []
    category_vars: list[tuple[int, ...]] = []
    for ci, cat in enumerate(puzzle.categories):
        members = []
        for rank, ent in enumerate(cat.entities):
            members.append(len(var_ids))
            var_ids.append(ent.id)
            var_names.append(ent.name)
            var_category.append(ci)
            var_rank.append(rank)
        category_vars.append(tuple(members))

    return CompiledPuzzle(
        puzzle=puzzle,
        n=len(anchor_cat.entities),
        row_ids=tuple(e.id for e in anchor_cat.entities),
        row_names=tuple(e.name for e in anchor_cat.entities),
        var_ids=tuple(var_ids),
        var_names=tuple(var_names),
        var_category=tuple(var_category),
        var_rank=tuple(var_rank),
        index={v: i for i, v in enumerate(var_ids)},
        category_ids=tuple(c.id for c in puzzle.categories),
        category_names=tuple(c.name for c in puzzle.categories),
        category_vars=tuple(category_vars),
        category_ordered=tuple(c.ordered for c in puzzle.categories),
        category_index={c.id: i for i, c in enumerate(puzzle.categories)},
        anchor=next(i for i, c in enumerate(puzzle.categories) if c.id == anchor_cat.id),
    )


def bits(mask: int):
    """Yield the indexes of set bits in ascending order."""
    index = 0
    while mask:
        if mask & 1:
            yield index
        mask >>= 1
        index += 1


def popcount(mask: int) -> int:
    return mask.bit_count()
