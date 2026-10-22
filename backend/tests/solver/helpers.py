"""Assertions shared by solver tests."""

from __future__ import annotations

from typing import Any

from solver import SolverLimits, SolveResult, Status, solve, verify_solution
from tests.solver.reference import brute_force_solutions

# Correctness checks must not depend on machine speed, so they use generous
# time and node budgets. They compare solutions only, so the trace is off;
# trace behaviour has its own tests (test_trace_and_hints.py).
ALL = SolverLimits(max_solutions=10_000, max_nodes=10_000_000, max_time_ms=600_000, max_trace_entries=0)
STANDARD = SolverLimits(max_nodes=10_000_000, max_time_ms=600_000, max_trace_entries=0)  # stops at 2 solutions


def canonical(solutions) -> list[tuple]:
    return sorted(tuple(sorted(s.items())) for s in solutions)


def expected_status(count: int) -> Status:
    return {0: Status.INCONSISTENT, 1: Status.UNIQUE}.get(count, Status.MULTIPLE)


def assert_matches_reference(data: dict[str, Any]) -> SolveResult:
    """Solver (full enumeration and standard 2-solution mode) must agree with brute force."""
    expected = brute_force_solutions(data)

    full = solve(data, ALL)
    assert full.stats.exhaustive, "small test puzzles must be searched exhaustively"
    assert full.proven_solution_count == len(expected)
    assert canonical(s.assignment for s in full.solutions) == canonical(expected)
    for s in full.solutions:
        assert verify_solution(data, s.assignment).valid

    default = solve(data, STANDARD)
    assert default.status is expected_status(len(expected))
    for s in default.solutions:
        assert s.assignment in expected
    return default
