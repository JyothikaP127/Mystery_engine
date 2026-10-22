"""Mystery Engine constraint solver.

A standalone package: it does not import FastAPI, SQLAlchemy, the web app,
or any AI service. Typical use::

    from solver import solve, SolverLimits, Status

    result = solve(puzzle_dict, SolverLimits(max_time_ms=2000))
    if result.status is Status.UNIQUE:
        print(result.solution.rows)

See backend/solver/README.md for the model, algorithm, and guarantees.
"""

from solver.hints import Hint, KnownFacts, find_hint
from solver.model import SCHEMA_VERSION, Puzzle
from solver.result import Solution, SolveResult, SolverLimits, SolverStats, Status, TraceEntry
from solver.search import SolverInternalError, select_variable, solve
from solver.validation import PuzzleValidationError, ValidationIssue, parse_puzzle, validate_puzzle
from solver.verify import VerificationResult, verify_solution

__all__ = [
    "SCHEMA_VERSION",
    "Hint",
    "KnownFacts",
    "Puzzle",
    "PuzzleValidationError",
    "Solution",
    "SolveResult",
    "SolverInternalError",
    "SolverLimits",
    "SolverStats",
    "Status",
    "TraceEntry",
    "ValidationIssue",
    "VerificationResult",
    "find_hint",
    "parse_puzzle",
    "select_variable",
    "solve",
    "validate_puzzle",
    "verify_solution",
]
