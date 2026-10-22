import pytest

from solver import KnownFacts, Status, find_hint, parse_puzzle, solve
from solver.examples import ALL_EXAMPLES, BROKEN_ALIBI, GARDEN_PARTY, LOOSE_ENDS, MIDNIGHT_RACE, STOLEN_LOCKET
from tests.solver.builders import con, people_pets
from tests.solver.generator import random_puzzles
from tests.solver.reference import brute_force_solutions
from tests.solver.test_search import INCONSISTENT_NEEDS_SEARCH, UNIQUE_NEEDS_SEARCH

PUZZLES = ALL_EXAMPLES + (UNIQUE_NEEDS_SEARCH, INCONSISTENT_NEEDS_SEARCH)


def scope_of(data, constraint_id: str) -> set[str]:
    """Entities a constraint can justify deductions about (from the definition)."""
    p = parse_puzzle(data)
    if constraint_id.startswith("category:"):
        cat = next(c for c in p.categories if c.id == constraint_id.split(":", 1)[1])
        return {e.id for e in cat.entities}
    constraint = next(c for c in p.constraints if c.id == constraint_id)
    ordered = {c.id: {e.id for e in c.entities} for c in p.categories}
    found: set[str] = set()

    def visit(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("a", "b", "entity", "speaker"):
                    if value is not None:
                        found.add(value)
                elif key == "entities" and isinstance(value, (list, tuple)) and value and isinstance(value[0], str):
                    found.update(value)
                elif key == "by":
                    found.update(ordered[value])
                else:
                    visit(value)
        elif isinstance(node, (list, tuple)):
            for item in node:
                visit(item)

    visit(constraint.model_dump())
    return found


# ------------------------------------------------------------- trace entries


def test_garden_party_trace_is_all_forced_deductions():
    result = solve(GARDEN_PARTY)
    assert result.stats.nodes == 0
    kinds = {t.kind for t in result.trace}
    assert kinds == {"elimination", "assignment"}
    assert all(t.is_forced and t.level == 0 and t.source == "propagation" for t in result.trace)
    first = result.trace[0]
    assert (first.kind, first.entity, first.row, first.constraint_ids) == ("elimination", "cat", "alice", ("c1",))
    assert first.explanation == "Cat is not with Alice: clue c1: Alice and Cat are apart."
    assert [t.step for t in result.trace] == list(range(1, len(result.trace) + 1))


@pytest.mark.parametrize("data", PUZZLES, ids=lambda p: p["id"])
def test_eliminations_cite_only_constraints_that_involve_the_entity(data):
    valid_ids = {c["id"] for c in data["constraints"]} | {f"category:{c['id']}" for c in data["categories"]}
    for t in solve(data).trace:
        if t.kind == "elimination":
            assert len(t.constraint_ids) == 1
            cid = t.constraint_ids[0]
            assert cid in valid_ids
            assert t.entity in scope_of(data, cid), (t.entity, cid)
        if t.kind in ("decision", "backtrack"):
            assert t.constraint_ids == ()  # guesses are never attributed to clues


@pytest.mark.parametrize("data", PUZZLES, ids=lambda p: p["id"])
def test_assignments_follow_from_earlier_eliminations(data):
    """An 'assignment' entry claims every other row was ruled out earlier on
    the current search path; replay the trace to confirm it."""
    rows = [e["id"] for e in data["categories"][0]["entities"]]
    stack: list[dict[str, set[str]]] = [{}]  # frame per level on the current path
    assignments = 0
    for t in solve(data).trace:
        if t.kind == "decision":
            # A guess opens a fresh frame; deeper frames belonged to a sibling branch.
            del stack[t.level:]
            stack.append({t.entity: set(rows) - {t.row}})
            continue
        if t.kind == "elimination":
            stack[t.level].setdefault(t.entity, set()).add(t.row)
        if t.kind == "assignment":
            assignments += 1
            assert t.constraint_ids == ()  # combines earlier steps; no single clue
            eliminated = set().union(*(frame.get(t.entity, set()) for frame in stack[: t.level + 1]))
            assert eliminated == set(rows) - {t.row}, t.explanation
    if data["id"] not in ("broken-alibi",):
        assert assignments > 0


def test_contradiction_at_level_zero_proves_inconsistency():
    result = solve(BROKEN_ALIBI)
    assert result.status is Status.INCONSISTENT
    last = result.trace[-1]
    assert last.kind == "contradiction" and last.level == 0 and last.source == "propagation"
    assert last.constraint_ids  # names the rule that could not be satisfied
    assert not any(t.kind == "decision" for t in result.trace)


def test_search_guesses_are_distinguishable_from_deductions():
    for data in (UNIQUE_NEEDS_SEARCH, MIDNIGHT_RACE, LOOSE_ENDS):
        trace = solve(data).trace
        decisions = [t for t in trace if t.kind == "decision"]
        assert decisions
        for t in decisions:
            assert t.source == "search" and t.level >= 1 and not t.is_forced
            assert "assumption" in t.explanation
        for t in trace:
            if t.level > 0:
                assert not t.is_forced  # holds only under an active guess


@pytest.mark.parametrize("data", random_puzzles(150, seed=7) + list(PUZZLES), ids=lambda p: p["id"])
def test_forced_deductions_are_true_in_every_solution(data):
    """Level-0 deductions must hold in all solutions (checked by brute force)."""
    solutions = brute_force_solutions(data)
    result = solve(data)
    for t in result.trace:
        if not t.is_forced:
            continue
        for s in solutions:
            if t.kind == "elimination":
                assert s[t.entity] != t.row, t.explanation
            else:
                assert s[t.entity] == t.row, t.explanation


# ---------------------------------------------------------------------- hints


def test_first_hint_is_the_first_forced_deduction():
    result = solve(GARDEN_PARTY)
    hint = find_hint(result)
    assert hint is not None
    assert (hint.kind, hint.entity, hint.row, hint.step) == ("elimination", "cat", "alice", 1)
    assert hint.constraint_ids == ("c1",)


def test_hints_skip_what_the_player_already_knows():
    result = solve(GARDEN_PARTY)
    first = find_hint(result)
    second = find_hint(result, KnownFacts(ruled_out=[(first.entity, first.row)]))
    assert second is not None and second.step > first.step

    # Placing the fish means its eliminations are no longer news.
    known = KnownFacts(placed={"fish": "bob"}, ruled_out=[("cat", "alice")])
    hint = find_hint(result, known)
    assert hint.entity != "fish"


def test_no_hint_once_everything_forced_is_known():
    result = solve(GARDEN_PARTY)
    placed = {t.entity: t.row for t in result.trace if t.kind == "assignment"}
    ruled_out = [(t.entity, t.row) for t in result.trace if t.kind == "elimination"]
    assert find_hint(result, KnownFacts(placed=placed, ruled_out=ruled_out)) is None


def test_hints_never_come_from_guesses():
    for data in (UNIQUE_NEEDS_SEARCH, MIDNIGHT_RACE, STOLEN_LOCKET, LOOSE_ENDS):
        result = solve(data)
        forced_steps = {t.step for t in result.trace if t.is_forced}
        known_elims: list[tuple[str, str]] = []
        known_placed: dict[str, str] = {}
        while (hint := find_hint(result, KnownFacts(placed=known_placed, ruled_out=known_elims))) is not None:
            assert hint.step in forced_steps
            if hint.kind == "elimination":
                known_elims.append((hint.entity, hint.row))
            else:
                known_placed[hint.entity] = hint.row
        # After the forced deductions run out, there is no hint rather than a guess.
        assert find_hint(result, KnownFacts(placed=known_placed, ruled_out=known_elims)) is None


def test_no_hints_for_inconsistent_puzzles():
    assert find_hint(solve(BROKEN_ALIBI)) is None
    assert find_hint(solve(people_pets([con("c1", "same", a="ann", b="cat"), con("c2", "same", a="bo", b="cat")]))) is None
