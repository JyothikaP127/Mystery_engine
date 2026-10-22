"""Propagation to a fixpoint, then depth-first backtracking search.

Search state is a list of bitmask domains. Each guess works on a *copy* of
its parent's list, so branches never share or corrupt state, and undoing a
guess is simply dropping the copy.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Mapping
from typing import Any

from solver.compiled import CompiledPuzzle, compile_puzzle
from solver.context import Context, Contradiction, LimitReached, Recorder
from solver.model import Puzzle
from solver.propagators import Propagator, build_propagators
from solver.result import Solution, SolveResult, SolverLimits, SolverStats, Status, StopReason
from solver.validation import parse_puzzle
from solver.verify import check_assignment


class SolverInternalError(RuntimeError):
    """The search produced something the independent checker rejected.

    This indicates a solver bug. It is raised instead of returning a result
    that might be wrong.
    """


def select_variable(domains: list[int]) -> int | None:
    """Minimum-remaining-values: the unresolved entity with the fewest
    possible rows. Ties go to the lowest variable index (definition order).
    Returns None when every entity is resolved."""
    best, best_size = None, 0
    for var, dom in enumerate(domains):
        size = dom.bit_count()
        if size > 1 and (best is None or size < best_size):
            best, best_size = var, size
            if size == 2:
                break  # nothing smaller is possible for an unresolved entity
    return best


class _Engine:
    def __init__(self, compiled: CompiledPuzzle, limits: SolverLimits, clock: Callable[[], float]):
        self.c = compiled
        self.limits = limits
        self.clock = clock
        self.start = clock()
        self.rec = Recorder(limits.max_trace_entries, self.start + limits.max_time_ms / 1000, clock)
        self.props: list[Propagator] = build_propagators(compiled)
        self.watchers: list[list[int]] = [[] for _ in compiled.var_ids]
        for pi, prop in enumerate(self.props):
            for var in prop.scope:
                self.watchers[var].append(pi)
        self.nodes = 0
        self.backtracks = 0
        self.solutions: list[Solution] = []

    # ----------------------------------------------------------- propagation

    def propagate(self, ctx: Context, queue: deque[int]) -> None:
        """Run propagators until nothing changes. Raises Contradiction."""
        queued = set(queue)
        while queue:
            self.rec.check_time()
            pi = queue.popleft()
            queued.discard(pi)
            self.rec.propagations += 1
            ctx.changed.clear()
            self.props[pi].propagate(ctx)
            for var in ctx.changed:
                for other in self.watchers[var]:
                    if other not in queued:
                        queued.add(other)
                        queue.append(other)

    # ---------------------------------------------------------------- search

    def run(self) -> tuple[bool, StopReason | None]:
        """Returns (exhaustive, stop_reason)."""
        domains = self.c.initial_domains()
        ctx = Context(self.c, domains, 0, self.rec)
        try:
            try:
                self.propagate(ctx, deque(range(len(self.props))))
            except Contradiction:
                return True, None
            self.search(domains, 0)
        except LimitReached as stop:
            return False, stop.reason
        return True, None

    def search(self, domains: list[int], level: int) -> None:
        var = select_variable(domains)
        if var is None:
            self.record_solution(domains)
            return
        entity = self.c.var_ids[var]
        name = self.c.var_names[var]
        for row in _rows(domains[var]):
            self.nodes += 1
            if self.nodes > self.limits.max_nodes:
                raise LimitReached("node_limit")
            self.rec.check_time()
            row_name = self.c.row_names[row]
            self.rec.add("decision", "search", level + 1, entity, self.c.row_ids[row], (),
                         f"Guess: {name} is with {row_name} (an assumption to test, not a deduction).")
            child = list(domains)
            child[var] = 1 << row
            ctx = Context(self.c, child, level + 1, self.rec)
            try:
                self.propagate(ctx, deque(self.watchers[var]))
            except Contradiction:
                self.backtracks += 1
                self.rec.add("backtrack", "search", level + 1, entity, self.c.row_ids[row], (),
                             f"Undo guess {name} with {row_name}: it leads to a contradiction.")
                continue
            self.search(child, level + 1)
            self.backtracks += 1
            self.rec.add("backtrack", "search", level + 1, entity, self.c.row_ids[row], (),
                         f"Undo guess {name} with {row_name}: everything after it has been explored.")

    def record_solution(self, domains: list[int]) -> None:
        c = self.c
        assignment = {c.var_ids[v]: c.row_ids[d.bit_length() - 1] for v, d in enumerate(domains)}
        check = check_assignment(c.puzzle, assignment)
        if not check.valid:
            raise SolverInternalError(f"search produced an invalid solution: {'; '.join(check.violations)}")
        rows: dict[str, dict[str, str]] = {row: {} for row in c.row_ids}
        for v, row in assignment.items():
            rows[row][c.category_ids[c.var_category[c.index[v]]]] = v
        self.solutions.append(Solution(assignment=assignment, rows=rows))
        if len(self.solutions) >= self.limits.max_solutions:
            raise LimitReached("solution_limit")


def _rows(mask: int):
    row = 0
    while mask:
        if mask & 1:
            yield row
        mask >>= 1
        row += 1


def decide_status(solutions_found: int, exhaustive: bool) -> Status:
    """Map search outcome to a status. Uniqueness and inconsistency need an
    exhaustive search; two distinct solutions prove MULTIPLE on their own."""
    if solutions_found >= 2:
        return Status.MULTIPLE
    if not exhaustive:
        return Status.UNVERIFIED
    return Status.UNIQUE if solutions_found == 1 else Status.INCONSISTENT


def solve(
    puzzle: Puzzle | Mapping[str, Any],
    limits: SolverLimits | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
) -> SolveResult:
    """Validate and solve ``puzzle``.

    Raises ``PuzzleValidationError`` for an invalid definition. Never returns
    an unverified solution: every solution passes the independent checker in ``solver.verify``.
    ``clock`` (seconds, monotonic) exists so tests can simulate slow searches.
    """
    parsed = parse_puzzle(puzzle)
    limits = limits or SolverLimits()
    engine = _Engine(compile_puzzle(parsed), limits, clock)
    exhaustive, stop_reason = engine.run()
    found = len(engine.solutions)
    stats = SolverStats(
        nodes=engine.nodes,
        propagations=engine.rec.propagations,
        eliminations=engine.rec.eliminations,
        backtracks=engine.backtracks,
        solutions_found=found,
        elapsed_ms=round((clock() - engine.start) * 1000, 3),
        exhaustive=exhaustive,
        stop_reason=stop_reason,
    )
    return SolveResult(
        status=decide_status(found, exhaustive),
        puzzle_id=parsed.id,
        solutions=tuple(engine.solutions),
        proven_solution_count=found if exhaustive else None,
        stats=stats,
        trace=tuple(engine.rec.entries),
        trace_truncated=engine.rec.truncated,
    )
