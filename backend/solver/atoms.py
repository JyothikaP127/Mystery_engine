"""Basic relations between two entities, on partially solved domains.

Each relation offers:

* ``evaluate`` - three-valued: True (holds in every completion), False (holds
  in none), or None (not decided yet). It may answer None when unsure, but
  never answers True/False wrongly.
* ``enforce`` - removes rows that cannot be part of any solution in which the
  relation holds. It only removes rows that are provably impossible.

Ordering relations compare *positions*: an entity's position in ordered
category O is the rank (0 = first) of the O entity that shares its row.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from solver.compiled import bits
from solver.context import Context

Truth = bool | None


def _is_anchor(ctx: Context, var: int) -> bool:
    """Anchor entities *are* the rows, so explanations name them directly."""
    return ctx.c.var_category[var] == ctx.c.anchor


# ------------------------------------------------------------------ same/diff


@dataclass(frozen=True)
class SameAtom:
    a: int
    b: int

    def scope(self, ctx_c) -> tuple[int, ...]:
        return (self.a, self.b)

    def describe(self, ctx: Context) -> str:
        return f"{ctx.name(self.a)} and {ctx.name(self.b)} are together"

    def evaluate(self, ctx: Context) -> Truth:
        c = ctx.c
        if c.var_category[self.a] == c.var_category[self.b]:
            return False  # two entities of one category never share a row
        da, db = ctx.domains[self.a], ctx.domains[self.b]
        if da & db == 0:
            return False
        if da == db and da & (da - 1) == 0:
            return True
        return None

    def enforce(self, ctx: Context, cid: str, because: str) -> None:
        if ctx.c.var_category[self.a] == ctx.c.var_category[self.b]:
            ctx.fail(cid, f"{because}: {self.describe(ctx)}, but they belong to the same category.")
        together = f"{because}: {ctx.name(self.a)} and {ctx.name(self.b)} are together"
        for x, y in ((self.a, self.b), (self.b, self.a)):
            if _is_anchor(ctx, y):
                reason = f"{together}."
            else:
                reason = f"{together}, and {ctx.name(y)} has already been ruled out there."
            ctx.keep(x, ctx.domains[y], cid, reason)

    def enforce_negation(self, ctx: Context, cid: str, because: str) -> None:
        DifferentAtom(self.a, self.b).enforce(ctx, cid, because)


@dataclass(frozen=True)
class DifferentAtom:
    a: int
    b: int

    def scope(self, ctx_c) -> tuple[int, ...]:
        return (self.a, self.b)

    def evaluate(self, ctx: Context) -> Truth:
        same = SameAtom(self.a, self.b).evaluate(ctx)
        return None if same is None else not same

    def enforce(self, ctx: Context, cid: str, because: str) -> None:
        for x, y in ((self.a, self.b), (self.b, self.a)):
            dx = ctx.domains[x]
            if dx & (dx - 1) == 0:
                row = dx.bit_length() - 1
                apart = f"{because}: {ctx.name(x)} and {ctx.name(y)} are apart"
                reason = f"{apart}." if _is_anchor(ctx, x) else f"{apart}, and {ctx.name(x)} is with {ctx.row_name(row)}."
                ctx.remove(y, dx, cid, reason)

    def enforce_negation(self, ctx: Context, cid: str, because: str) -> None:
        SameAtom(self.a, self.b).enforce(ctx, cid, because)


# ------------------------------------------------------------------- ordering

_RELATIONS: dict[str, Callable[[int, int, int], bool]] = {
    "before": lambda pa, pb, k: pa < pb,
    "after": lambda pa, pb, k: pa > pb,
    "adjacent": lambda pa, pb, k: abs(pa - pb) == 1,
    "offset": lambda pa, pb, k: pb - pa == k,
}

_WORDING = {
    "before": "{a} comes before {b} in {by}",
    "after": "{a} comes after {b} in {by}",
    "adjacent": "{a} is next to {b} in {by}",
    "offset": "{b} is exactly {k} place(s) after {a} in {by}",
}


@dataclass(frozen=True)
class OrderAtom:
    kind: str     # before | after | adjacent | offset
    a: int
    b: int
    by: int       # ordered category index
    offset: int = 0

    def scope(self, c) -> tuple[int, ...]:
        return (self.a, self.b, *c.category_vars[self.by])

    def describe(self, ctx: Context) -> str:
        return _WORDING[self.kind].format(
            a=ctx.name(self.a), b=ctx.name(self.b), by=ctx.c.category_names[self.by], k=self.offset
        )

    def holds(self, pa: int, pb: int) -> bool:
        return _RELATIONS[self.kind](pa, pb, self.offset)

    # -- position helpers (bitmasks over ranks)

    def _rank_masks_by_row(self, ctx: Context) -> list[int]:
        """For each row: ranks of the ordered-category entities that may be there."""
        c = ctx.c
        by_row = [0] * c.n
        for o in c.category_vars[self.by]:
            rank_bit = 1 << c.var_rank[o]
            for row in bits(ctx.domains[o]):
                by_row[row] |= rank_bit
        return by_row

    def _positions(self, ctx: Context, var: int, by_row: list[int]) -> tuple[list[int], int]:
        """Possible positions of ``var`` per row it may occupy, and their union."""
        c = ctx.c
        per_row = [0] * c.n
        if c.var_category[var] == self.by:
            fixed = 1 << c.var_rank[var]
            for row in bits(ctx.domains[var]):
                per_row[row] = fixed
            return per_row, fixed
        union = 0
        for row in bits(ctx.domains[var]):
            per_row[row] = by_row[row]
            union |= by_row[row]
        return per_row, union

    def _supported(self, mine: int, other: int, mine_is_a: bool) -> int:
        """Positions in ``mine`` that have a partner position in ``other``."""
        ok = 0
        for p in bits(mine):
            for q in bits(other):
                if self.holds(p, q) if mine_is_a else self.holds(q, p):
                    ok |= 1 << p
                    break
        return ok

    def evaluate(self, ctx: Context) -> Truth:
        c = ctx.c
        if c.var_category[self.a] == self.by and c.var_category[self.b] == self.by:
            return self.holds(c.var_rank[self.a], c.var_rank[self.b])
        by_row = self._rank_masks_by_row(ctx)
        _, pa = self._positions(ctx, self.a, by_row)
        _, pb = self._positions(ctx, self.b, by_row)
        if self._supported(pa, pb, True) == 0:
            return False
        # True only if a and b can never share a row (a shared row gives equal
        # positions, which no relation allows) and every position pair works.
        never_shared = (
            c.var_category[self.a] == c.var_category[self.b]
            or ctx.domains[self.a] & ctx.domains[self.b] == 0
        )
        if never_shared and all(self.holds(p, q) for p in bits(pa) for q in bits(pb)):
            return True
        return None

    def enforce(self, ctx: Context, cid: str, because: str) -> None:
        by_row = self._rank_masks_by_row(ctx)
        per_a, pa = self._positions(ctx, self.a, by_row)
        per_b, pb = self._positions(ctx, self.b, by_row)
        ok_a = self._supported(pa, pb, True)
        ok_b = self._supported(pb, pa, False)
        what = self.describe(ctx)
        for var, per_row, ok in ((self.a, per_a, ok_a), (self.b, per_b, ok_b)):
            bad = 0
            for row in bits(ctx.domains[var]):
                if per_row[row] & ok == 0:
                    bad |= 1 << row
            if bad:
                ctx.remove(var, bad, cid, f"{because}: {what}, which is impossible from that row "
                           "given the positions still available.")
        # Once a (or b) has a known row, that row's position must be one that
        # allows the relation, so other ordered entities cannot sit there.
        c = ctx.c
        for var, ok in ((self.a, ok_a), (self.b, ok_b)):
            dv = ctx.domains[var]
            if c.var_category[var] == self.by or dv & (dv - 1):
                continue
            row = dv.bit_length() - 1
            for o in c.category_vars[self.by]:
                if not (ok >> c.var_rank[o] & 1) and ctx.domains[o] >> row & 1:
                    where = "" if _is_anchor(ctx, var) else f", and {ctx.name(var)} is with {ctx.row_name(row)}"
                    ctx.remove(o, dv, cid, f"{because}: {what}{where}; {ctx.name(o)} in that row would make it "
                               "impossible.")

    def enforce_negation(self, ctx: Context, cid: str, because: str) -> None:
        # Negated ordering ("not before" also allows sharing a row) is only
        # checked, not propagated: evaluate() still detects violations once
        # the rows are known.
        return None
