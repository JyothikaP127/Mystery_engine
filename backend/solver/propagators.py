"""Constraint propagators and the registry that builds them.

Every propagator has an ``id`` (the constraint id it explains deductions
with), a ``scope`` (variables whose changes should re-run it), and
``propagate(ctx)``, which removes only provably impossible rows.

To support a new constraint type: add its model in ``solver.model``, its
checks in ``solver.validation``, its meaning in ``solver.verify``, and a
builder here registered in ``BUILDERS``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from solver import claims
from solver.atoms import DifferentAtom, OrderAtom, SameAtom
from solver.compiled import CompiledPuzzle, bits
from solver.context import Context


@dataclass(frozen=True)
class FixedPropagator:
    id: str
    var: int
    row: int
    scope: tuple[int, ...] = ()

    def propagate(self, ctx: Context) -> None:
        ctx.keep(self.var, 1 << self.row, self.id,
                 f"clue {self.id} places {ctx.name(self.var)} with {ctx.row_name(self.row)}.")


@dataclass(frozen=True)
class ExcludedPropagator:
    id: str
    var: int
    row: int
    scope: tuple[int, ...] = ()

    def propagate(self, ctx: Context) -> None:
        ctx.remove(self.var, 1 << self.row, self.id,
                   f"clue {self.id} rules this out directly.")


@dataclass(frozen=True)
class AtomPropagator:
    id: str
    atom: SameAtom | DifferentAtom | OrderAtom
    scope: tuple[int, ...]

    def propagate(self, ctx: Context) -> None:
        self.atom.enforce(ctx, self.id, f"clue {self.id}")


@dataclass(frozen=True)
class AllDifferentPropagator:
    """Entities in pairwise different rows.

    ``rule`` states the requirement in explanations, and ``group`` names the
    entities ("a Pet", "one of the entities in clue c5").
    """

    id: str
    vars: tuple[int, ...]
    rule: str
    group: str
    scope: tuple[int, ...]

    def propagate(self, ctx: Context) -> None:
        domains = ctx.domains
        # 1. A placed entity rules its row out for the others.
        placed: dict[int, int] = {}  # row -> entity placed there
        placed_mask = 0
        for x in self.vars:
            dx = domains[x]
            if dx & (dx - 1) == 0:
                row = dx.bit_length() - 1
                if row in placed:
                    other = placed[row]
                    ctx.fail(self.id, f"{ctx.name(other)} and {ctx.name(x)} are both with {ctx.row_name(row)}, "
                             f"but {self.rule}.")
                placed[row] = x
                placed_mask |= dx
        if placed_mask:
            for y in self.vars:
                dy = domains[y]
                overlap = dy & placed_mask
                if dy & (dy - 1) == 0:
                    overlap &= ~dy  # its own placement
                for row in bits(overlap):
                    x = placed[row]
                    ctx.remove(y, 1 << row, self.id, f"{ctx.name(x)} is already with {ctx.row_name(row)}, "
                               f"and {self.rule}.")
        # 2. Pigeonhole: k entities need k distinct rows.
        union = 0
        for x in self.vars:
            union |= domains[x]
        k = len(self.vars)
        if union.bit_count() < k:
            ctx.fail(self.id, f"{self.rule}, so {k} entities need {k} different rows, "
                     f"but only {union.bit_count()} rows remain possible for them.")
        # 3. With exactly k rows for k entities, every row must be used, so a
        #    row with a single candidate belongs to that candidate.
        if union.bit_count() == k:
            for row in bits(union):
                candidates = [x for x in self.vars if domains[x] >> row & 1]
                if len(candidates) == 1 and domains[candidates[0]] != 1 << row:
                    x = candidates[0]
                    ctx.keep(x, 1 << row, self.id,
                             f"{ctx.row_name(row)} needs {self.group}, and {ctx.name(x)} is the only one that can "
                             f"still go there, so {ctx.name(x)} goes with {ctx.row_name(row)}.")


@dataclass(frozen=True)
class ClaimPropagator:
    id: str
    node: claims.Node
    scope: tuple[int, ...]

    def propagate(self, ctx: Context) -> None:
        claims.enforce(self.node, True, ctx, self.id, f"clue {self.id} must be true")


@dataclass(frozen=True)
class TruthCountPropagator:
    id: str
    statement_ids: tuple[str, ...]
    nodes: tuple[claims.Node, ...]
    min_true: int
    max_true: int
    scope: tuple[int, ...]

    def propagate(self, ctx: Context) -> None:
        values = [claims.evaluate(n, ctx) for n in self.nodes]
        true_count = sum(v is True for v in values)
        unknown = [i for i, v in enumerate(values) if v is None]
        rule = self._rule()
        if true_count > self.max_true:
            ctx.fail(self.id, f"{rule}, but {true_count} are already true.")
        if true_count + len(unknown) < self.min_true:
            ctx.fail(self.id, f"{rule}, but at most {true_count + len(unknown)} can still be true.")
        if not unknown:
            return
        if true_count == self.max_true:
            for i in unknown:
                claims.enforce(self.nodes[i], False, ctx, self.id,
                               f"{rule} and {true_count} already are, so statement {self.statement_ids[i]} must be false")
        elif true_count + len(unknown) == self.min_true:
            for i in unknown:
                claims.enforce(self.nodes[i], True, ctx, self.id,
                               f"{rule} and only {len(unknown) + true_count} still can be, "
                               f"so statement {self.statement_ids[i]} must be true")

    def _rule(self) -> str:
        if self.min_true == self.max_true:
            return f"exactly {self.min_true} of the statements in {self.id} are true"
        return f"between {self.min_true} and {self.max_true} of the statements in {self.id} are true"


Propagator = (
    FixedPropagator | ExcludedPropagator | AtomPropagator | AllDifferentPropagator
    | ClaimPropagator | TruthCountPropagator
)


# --------------------------------------------------------------------- builders


def _order_atom(constraint, c: CompiledPuzzle) -> OrderAtom:
    return OrderAtom(
        constraint.type, c.index[constraint.a], c.index[constraint.b],
        c.category_index[constraint.by], getattr(constraint, "offset", 0),
    )


def _build_order(con, c: CompiledPuzzle) -> Propagator:
    atom = _order_atom(con, c)
    return AtomPropagator(con.id, atom, atom.scope(c))


def _build_claim(con, c: CompiledPuzzle) -> Propagator:
    node = claims.compile_claim(con.claim, c)
    return ClaimPropagator(con.id, node, tuple(sorted(claims.scope(node, c))))


def _build_truth_count(con, c: CompiledPuzzle) -> Propagator:
    nodes = tuple(claims.compile_claim(s.claim, c) for s in con.statements)
    scope: set[int] = set()
    for node in nodes:
        scope |= claims.scope(node, c)
    return TruthCountPropagator(
        con.id, tuple(s.id for s in con.statements), nodes, con.min_true, con.max_true, tuple(sorted(scope))
    )


BUILDERS: dict[str, Callable[[object, CompiledPuzzle], Propagator]] = {
    "same": lambda con, c: AtomPropagator(con.id, SameAtom(c.index[con.a], c.index[con.b]),
                                          (c.index[con.a], c.index[con.b])),
    "different": lambda con, c: AtomPropagator(con.id, DifferentAtom(c.index[con.a], c.index[con.b]),
                                               (c.index[con.a], c.index[con.b])),
    "fixed": lambda con, c: FixedPropagator(con.id, c.index[con.entity], c.row_ids.index(con.row)),
    "excluded": lambda con, c: ExcludedPropagator(con.id, c.index[con.entity], c.row_ids.index(con.row)),
    "all_different": lambda con, c: AllDifferentPropagator(
        con.id, tuple(c.index[e] for e in con.entities),
        f"clue {con.id} puts these entities in different rows",
        f"one of the entities in clue {con.id} (they need every remaining row)",
        tuple(c.index[e] for e in con.entities)),
    "before": _build_order,
    "after": _build_order,
    "adjacent": _build_order,
    "offset": _build_order,
    "claim": _build_claim,
    "truth_count": _build_truth_count,
}


def build_propagators(c: CompiledPuzzle) -> list[Propagator]:
    """Implicit one-entity-per-row rules first, then one per constraint."""
    props: list[Propagator] = []
    for ci, members in enumerate(c.category_vars):
        if ci == c.anchor:
            continue  # anchor entities are fixed to their own rows
        name = c.category_names[ci]
        props.append(AllDifferentPropagator(
            f"category:{c.category_ids[ci]}", members,
            f"each row has exactly one {name}", f"a {name}", members))
    for con in c.puzzle.constraints:
        builder = BUILDERS.get(con.type)
        if builder is None:  # validation prevents this; never guess
            raise TypeError(f"no propagator for constraint type {con.type!r}")
        props.append(builder(con, c))
    return props
