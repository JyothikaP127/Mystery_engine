import copy
import itertools

import pytest

import solver.search as search_module
from solver import (
    SolverInternalError,
    SolverLimits,
    Status,
    VerificationResult,
    select_variable,
    solve,
)
from solver.examples import ALL_EXAMPLES, LOOSE_ENDS, MIDNIGHT_RACE
from tests.solver.builders import category, con, people_pets, puzzle
from tests.solver.reference import brute_force_solutions

# A unique puzzle whose claims propagate weakly, so search finds the solution
# and must keep going to prove nothing else exists.
UNIQUE_NEEDS_SEARCH = puzzle(
    [category("k0", ["a0", "a1", "a2", "a3"]), category("k1", ["b0", "b1", "b2", "b3"], ordered=True)],
    [
        con("c0", "claim", claim={"type": "not", "claim": {
            "type": "iff",
            "left": {"type": "after", "a": "b2", "b": "a0", "by": "k1"},
            "right": {"type": "after", "a": "a2", "b": "a0", "by": "k1"},
        }}),
        con("c1", "claim", claim={"type": "adjacent", "a": "a1", "b": "b3", "by": "k1"}),
    ],
    pid="unique-needs-search",
)

# An inconsistent puzzle that propagation alone cannot refute.
INCONSISTENT_NEEDS_SEARCH = puzzle(
    [category("k0", ["e0_0", "e0_1", "e0_2", "e0_3"]),
     category("k1", ["e1_0", "e1_1", "e1_2", "e1_3"], ordered=True),
     category("k2", ["e2_0", "e2_1", "e2_2", "e2_3"], ordered=True)],
    [
        con("c0", "claim", claim={"type": "offset", "a": "e2_1", "b": "e0_3", "by": "k1", "offset": -3}),
        con("c1", "adjacent", a="e0_3", b="e1_0", by="k2"),
        con("c2", "after", a="e1_1", b="e0_3", by="k1"),
    ],
    pid="inconsistent-needs-search",
)


def test_fixture_puzzles_have_the_claimed_properties():
    assert len(brute_force_solutions(UNIQUE_NEEDS_SEARCH)) == 1
    assert brute_force_solutions(INCONSISTENT_NEEDS_SEARCH) == []


# ---------------------------------------------------------------- backtracking


def test_backtracking_finds_a_unique_solution():
    result = solve(UNIQUE_NEEDS_SEARCH)
    assert result.status is Status.UNIQUE
    assert result.stats.nodes > 1 and result.stats.backtracks > 0
    assert result.solution.assignment == brute_force_solutions(UNIQUE_NEEDS_SEARCH)[0]
    assert any(t.kind == "decision" for t in result.trace)


def test_exhaustive_search_proves_inconsistency():
    result = solve(INCONSISTENT_NEEDS_SEARCH)
    assert result.status is Status.INCONSISTENT
    assert result.stats.exhaustive and result.stats.nodes > 1
    assert result.proven_solution_count == 0


def test_contradictions_are_followed_by_backtracking():
    trace = solve(INCONSISTENT_NEEDS_SEARCH).trace
    for i, entry in enumerate(trace):
        if entry.kind == "contradiction" and entry.level > 0:
            following = trace[i + 1]
            assert following.kind == "backtrack"
            assert following.level == entry.level


# ------------------------------------------------------------------------ MRV


def test_select_variable_prefers_fewest_remaining_rows():
    assert select_variable([0b1, 0b111, 0b110, 0b1111]) == 2
    assert select_variable([0b1, 0b1111, 0b0111, 0b1011]) == 2  # first of the 3-sized ties
    assert select_variable([0b1, 0b10, 0b100]) is None          # everything resolved


def test_search_branches_on_the_mrv_variable():
    """Rebuild domains from the level-0 trace and check the first guess."""
    from solver.compiled import compile_puzzle
    from solver.validation import parse_puzzle

    for data in (UNIQUE_NEEDS_SEARCH, LOOSE_ENDS, MIDNIGHT_RACE, INCONSISTENT_NEEDS_SEARCH):
        compiled = compile_puzzle(parse_puzzle(data))
        domains = compiled.initial_domains()
        result = solve(data)
        decisions = [t for t in result.trace if t.kind == "decision"]
        assert decisions, data["id"]
        for t in result.trace:
            if t.kind == "decision":
                break
            if t.kind == "elimination":
                var = compiled.index[t.entity]
                domains[var] &= ~(1 << compiled.row_ids.index(t.row))
        expected = select_variable(domains)
        assert decisions[0].entity == compiled.var_ids[expected]
        # Values are tried in row order: the first guess is the lowest open row.
        lowest = (domains[expected] & -domains[expected]).bit_length() - 1
        assert decisions[0].row == compiled.row_ids[lowest]


# --------------------------------------------------------------------- limits


def test_stopping_before_any_solution_is_unverified():
    result = solve(UNIQUE_NEEDS_SEARCH, SolverLimits(max_nodes=1))
    assert result.status is Status.UNVERIFIED
    assert result.stats.stop_reason == "node_limit"
    assert result.stats.exhaustive is False
    assert result.proven_solution_count is None


def test_one_solution_then_limit_is_unverified_not_unique():
    seen = []
    for limit in range(1, 10):
        result = solve(UNIQUE_NEEDS_SEARCH, SolverLimits(max_nodes=limit))
        if result.stats.solutions_found == 1 and not result.stats.exhaustive:
            seen.append(limit)
            assert result.status is Status.UNVERIFIED
            assert result.solution is None  # never presented as the unique answer
            assert len(result.solutions) == 1
    assert seen, "expected some node limit to stop right after the first solution"


def test_inconsistent_search_cut_short_is_unverified():
    result = solve(INCONSISTENT_NEEDS_SEARCH, SolverLimits(max_nodes=3))
    assert result.status is Status.UNVERIFIED
    assert result.stats.stop_reason == "node_limit"


def test_two_solutions_prove_multiple_even_when_stopped():
    result = solve(LOOSE_ENDS)
    assert result.status is Status.MULTIPLE
    assert result.stats.stop_reason == "solution_limit"
    assert result.stats.exhaustive is False
    assert result.proven_solution_count is None


def test_higher_solution_limit_enumerates_everything():
    result = solve(LOOSE_ENDS, SolverLimits(max_solutions=50))
    assert result.status is Status.MULTIPLE
    assert result.stats.exhaustive
    assert result.proven_solution_count == 4 == len(result.solutions)


class FakeClock:
    """Starts at 0 and advances ``step`` seconds per reading, after ``free`` free readings."""

    def __init__(self, step: float, free: int = 1):
        self.now, self.step, self.free = 0.0, step, free

    def __call__(self) -> float:
        if self.free > 0:
            self.free -= 1
        else:
            self.now += self.step
        return self.now


def test_time_limit_is_checked_during_propagation():
    result = solve(MIDNIGHT_RACE, SolverLimits(max_time_ms=1000), clock=FakeClock(step=5.0))
    assert result.status is Status.UNVERIFIED
    assert result.stats.stop_reason == "time_limit"
    assert result.stats.propagations == 0  # stopped inside the first propagation loop
    assert result.stats.nodes == 0


def test_time_limit_is_checked_during_search():
    # Plenty of time for root propagation, then the clock jumps.
    calls = {"n": 0}

    def ticking() -> float:
        calls["n"] += 1
        return 0.0 if calls["n"] < 60 else 100.0

    result = solve(INCONSISTENT_NEEDS_SEARCH, SolverLimits(max_time_ms=1000), clock=ticking)
    assert result.status is Status.UNVERIFIED
    assert result.stats.stop_reason == "time_limit"
    assert result.stats.nodes >= 1


def test_trace_limit_truncates_without_affecting_results():
    full = solve(LOOSE_ENDS)
    short = solve(LOOSE_ENDS, SolverLimits(max_trace_entries=2))
    assert len(short.trace) == 2 and short.trace_truncated
    assert not full.trace_truncated
    assert short.status == full.status and short.solutions == full.solutions


def test_largest_allowed_puzzle_is_handled_within_limits():
    cats = [category(f"k{c}", [f"e{c}_{i}" for i in range(12)], ordered=c == 1) for c in range(8)]
    result = solve(puzzle(cats, [con("o", "before", a="e2_0", b="e3_0", by="k1")]),
                   SolverLimits(max_time_ms=20_000, max_trace_entries=1000))
    assert result.status is Status.MULTIPLE
    assert all(len(s.assignment) == 96 for s in result.solutions)


# ---------------------------------------------------- isolation and stability


def test_repeated_solves_are_identical():
    for data in ALL_EXAMPLES + (UNIQUE_NEEDS_SEARCH, INCONSISTENT_NEEDS_SEARCH):
        first, second = solve(data), solve(data)
        assert first.status == second.status
        assert first.solutions == second.solutions
        assert [t.to_dict() for t in first.trace] == [t.to_dict() for t in second.trace]
        assert (first.stats.nodes, first.stats.propagations) == (second.stats.nodes, second.stats.propagations)


def test_interleaved_puzzles_do_not_leak_state():
    puzzles = ALL_EXAMPLES + (UNIQUE_NEEDS_SEARCH, INCONSISTENT_NEEDS_SEARCH)
    fresh = {p["id"]: solve(p) for p in puzzles}
    for p in itertools.chain(puzzles, reversed(puzzles), puzzles):
        again = solve(p)
        assert again.status == fresh[p["id"]].status
        assert again.solutions == fresh[p["id"]].solutions


def test_sibling_branches_do_not_contaminate_each_other():
    # Every solution of an unconstrained grid differs; if branches shared
    # domains, later solutions would be missing or duplicated.
    data = people_pets()
    result = solve(data, SolverLimits(max_solutions=100))
    assignments = [tuple(sorted(s.assignment.items())) for s in result.solutions]
    assert len(assignments) == len(set(assignments)) == 6


def test_input_puzzle_is_not_modified():
    data = copy.deepcopy(MIDNIGHT_RACE)
    solve(data)
    solve(data, SolverLimits(max_nodes=1))
    assert data == MIDNIGHT_RACE


def test_every_returned_solution_goes_through_the_independent_checker(monkeypatch):
    calls = []

    def rejecting(puzzle, assignment):
        calls.append(assignment)
        return VerificationResult(False, ("simulated failure",))

    monkeypatch.setattr(search_module, "check_assignment", rejecting)
    with pytest.raises(SolverInternalError, match="simulated failure"):
        solve(people_pets([con("c1", "same", a="ann", b="cat")]))
    assert calls
