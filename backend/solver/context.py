"""Shared state for propagation: domains, trace recording, and limit checks."""

from __future__ import annotations

from collections.abc import Callable

from solver.compiled import CompiledPuzzle, bits
from solver.result import StopReason, TraceEntry, TraceKind, TraceSource


class Contradiction(Exception):
    """Some entity has no possible row left (or a constraint cannot hold)."""


class LimitReached(Exception):
    def __init__(self, reason: StopReason):
        super().__init__(reason)
        self.reason = reason


class Recorder:
    """Collects trace entries and statistics for one solve."""

    def __init__(self, max_entries: int, deadline: float, clock: Callable[[], float]):
        self.entries: list[TraceEntry] = []
        self.max_entries = max_entries
        self.truncated = False
        self.deadline = deadline
        self.clock = clock
        self.propagations = 0
        self.eliminations = 0

    @property
    def full(self) -> bool:
        """True once no more entries will be kept (messages can be skipped)."""
        if len(self.entries) >= self.max_entries:
            self.truncated = True
            return True
        return False

    def check_time(self) -> None:
        if self.clock() >= self.deadline:
            raise LimitReached("time_limit")

    def add(
        self,
        kind: TraceKind,
        source: TraceSource,
        level: int,
        entity: str | None,
        row: str | None,
        constraint_ids: tuple[str, ...],
        explanation: str,
    ) -> None:
        if len(self.entries) >= self.max_entries:
            self.truncated = True
            return
        self.entries.append(
            TraceEntry(len(self.entries) + 1, kind, source, level, entity, row, constraint_ids, explanation)
        )


class Context:
    """Domains for one search node plus helpers that record every change.

    ``domains`` is owned by this node: search copies the list before each
    guess, so changes here can never leak into a sibling branch.
    """

    def __init__(self, compiled: CompiledPuzzle, domains: list[int], level: int, recorder: Recorder):
        self.c = compiled
        self.domains = domains
        self.level = level
        self.rec = recorder
        self.changed: list[int] = []

    def name(self, var: int) -> str:
        return self.c.var_names[var]

    def row_name(self, row: int) -> str:
        return self.c.row_names[row]

    def remove(self, var: int, rows_mask: int, cid: str, reason: str) -> bool:
        """Remove the rows in ``rows_mask`` from ``var``'s domain.

        ``reason`` completes the sentence "X is not with R: <reason>".
        Returns True if anything changed. Raises Contradiction if the domain
        becomes empty.
        """
        current = self.domains[var]
        removed = current & rows_mask
        if not removed:
            return False
        remaining = current & ~rows_mask
        self.domains[var] = remaining
        self.changed.append(var)
        entity = self.c.var_ids[var]
        if self.rec.full:
            self.rec.eliminations += removed.bit_count()
            if remaining == 0:
                raise Contradiction()
            return True
        for row in bits(removed):
            self.rec.eliminations += 1
            self.rec.add(
                "elimination", "propagation", self.level, entity, self.c.row_ids[row], (cid,),
                f"{self.name(var)} is not with {self.row_name(row)}: {reason}",
            )
        if remaining == 0:
            self.rec.add(
                "contradiction", "propagation", self.level, entity, None, (cid,),
                f"{self.name(var)} has no possible row left.",
            )
            raise Contradiction()
        if remaining & (remaining - 1) == 0:
            row = remaining.bit_length() - 1
            self.rec.add(
                "assignment", "propagation", self.level, entity, self.c.row_ids[row], (),
                f"{self.name(var)} must be with {self.row_name(row)}: every other row has been ruled out "
                "by the steps above.",
            )
        return True

    def keep(self, var: int, rows_mask: int, cid: str, reason: str) -> bool:
        """Remove every row *not* in ``rows_mask``."""
        return self.remove(var, ~rows_mask & self.c.full_mask, cid, reason)

    def fail(self, cid: str, explanation: str) -> None:
        self.rec.add("contradiction", "propagation", self.level, None, None, (cid,), explanation)
        raise Contradiction()
