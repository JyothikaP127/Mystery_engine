"""Solver limits, results, statistics, and deduction trace entries."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SolverLimits(BaseModel):
    """Resource limits for one solve. Invalid values are rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Stop after this many distinct solutions. 2 is enough to tell UNIQUE
    # from MULTIPLE; larger values list more solutions.
    max_solutions: int = Field(default=2, ge=2, le=10_000)
    # Search nodes = decisions tried during backtracking.
    max_nodes: int = Field(default=100_000, ge=1, le=10_000_000)
    # Wall-clock budget, measured with a monotonic clock. Checked during both
    # search and propagation.
    max_time_ms: int = Field(default=5_000, ge=1, le=600_000)
    # Trace entries kept (later entries are dropped, and the result says so).
    max_trace_entries: int = Field(default=10_000, ge=0, le=1_000_000)


class Status(str, Enum):
    INCONSISTENT = "INCONSISTENT"  # exhaustive search proved zero solutions
    UNIQUE = "UNIQUE"              # exhaustive search proved exactly one
    MULTIPLE = "MULTIPLE"          # at least two distinct solutions found
    UNVERIFIED = "UNVERIFIED"      # a limit stopped the search before proof


StopReason = Literal["node_limit", "time_limit", "solution_limit"]
TraceKind = Literal["elimination", "assignment", "decision", "backtrack", "contradiction"]
TraceSource = Literal["propagation", "search"]


@dataclass(frozen=True, slots=True)
class TraceEntry:
    """One step of the solver's reasoning.

    * ``source="propagation"``: a consequence of ``constraint_ids`` applied to
      the possibilities left by earlier steps at the same or lower ``level``.
    * ``source="search"``: a guess (``decision``) or undoing a guess
      (``backtrack``). Never a logical deduction.
    * ``level`` is the number of active search guesses. Level 0 entries follow
      from the puzzle alone; higher levels hold only under the active guesses.
    """

    step: int
    kind: TraceKind
    source: TraceSource
    level: int
    entity: str | None
    row: str | None
    constraint_ids: tuple[str, ...]
    explanation: str

    @property
    def is_forced(self) -> bool:
        """True for deductions that follow from the puzzle with no guesses."""
        return self.source == "propagation" and self.level == 0 and self.kind in ("elimination", "assignment")

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["constraint_ids"] = list(self.constraint_ids)
        return data


@dataclass(frozen=True, slots=True)
class Solution:
    """A complete, independently verified assignment.

    ``assignment`` maps every entity id to its row (an anchor entity id).
    ``rows`` maps each row to {category id: entity id}.
    """

    assignment: dict[str, str]
    rows: dict[str, dict[str, str]]

    def to_dict(self) -> dict[str, Any]:
        return {"assignment": dict(self.assignment), "rows": {r: dict(v) for r, v in self.rows.items()}}


@dataclass(frozen=True, slots=True)
class SolverStats:
    nodes: int = 0             # search decisions tried
    propagations: int = 0      # constraint propagator runs
    eliminations: int = 0      # (entity, row) possibilities removed
    backtracks: int = 0        # decisions undone after a contradiction
    solutions_found: int = 0
    elapsed_ms: float = 0.0
    exhaustive: bool = False   # True only if the whole search space was covered
    stop_reason: StopReason | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class SolveResult:
    status: Status
    puzzle_id: str
    solutions: tuple[Solution, ...]
    # Exact total number of solutions, known only when the search was
    # exhaustive. None means "at least len(solutions)".
    proven_solution_count: int | None
    stats: SolverStats
    trace: tuple[TraceEntry, ...] = field(repr=False)
    trace_truncated: bool = False

    @property
    def solution(self) -> Solution | None:
        """The solution if it is proven unique, otherwise None."""
        return self.solutions[0] if self.status is Status.UNIQUE else None

    def to_dict(self, include_trace: bool = True) -> dict[str, Any]:
        data: dict[str, Any] = {
            "status": self.status.value,
            "puzzle_id": self.puzzle_id,
            "solutions": [s.to_dict() for s in self.solutions],
            "proven_solution_count": self.proven_solution_count,
            "stats": self.stats.to_dict(),
            "trace_truncated": self.trace_truncated,
        }
        if include_trace:
            data["trace"] = [t.to_dict() for t in self.trace]
        return data
