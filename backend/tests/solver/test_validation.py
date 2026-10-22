import copy

import pytest
from pydantic import ValidationError

from solver import (
    Puzzle,
    PuzzleValidationError,
    SolverLimits,
    parse_puzzle,
    solve,
    validate_puzzle,
)
from solver.examples import ALL_EXAMPLES
from tests.solver.builders import category, con, people_pets, puzzle, race


def codes(data) -> list[tuple[str, str]]:
    return [(i.path, i.code) for i in validate_puzzle(data)]


@pytest.mark.parametrize("example", ALL_EXAMPLES, ids=lambda p: p["id"])
def test_examples_are_valid(example):
    assert validate_puzzle(example) == []
    assert isinstance(parse_puzzle(example), Puzzle)


def test_duplicate_category_and_entity_ids():
    data = puzzle([category("x", ["a", "b"]), category("x", ["c", "a"])])
    found = codes(data)
    assert ("categories[1].id", "duplicate_id") in found
    assert ("categories[1].entities[1].id", "duplicate_id") in found


def test_entity_id_may_not_reuse_a_category_id():
    data = puzzle([category("pet", ["a", "b"]), category("other", ["pet", "c"])])
    assert ("categories[1].entities[0].id", "duplicate_id") in codes(data)


def test_duplicate_constraint_and_statement_ids():
    claim = {"type": "same", "a": "ann", "b": "cat"}
    data = people_pets([
        con("c1", "same", a="ann", b="cat"),
        con("c1", "different", a="bo", b="dog"),
        con("t", "truth_count", min_true=1, max_true=1,
            statements=[{"id": "s", "claim": claim}, {"id": "s", "claim": claim}]),
    ])
    found = codes(data)
    assert ("constraints[1].id", "duplicate_id") in found
    assert ("constraints[2].statements[1].id", "duplicate_id") in found


def test_unknown_references_are_reported_with_paths():
    data = people_pets([
        con("c1", "same", a="ann", b="unicorn"),
        con("c2", "fixed", entity="cat", row="nobody"),
        con("c3", "different", a="pet", b="cat"),
        con("c4", "all_different", entities=["cat", "ghost"]),
    ])
    found = codes(data)
    assert ("constraints[0].b", "unknown_entity") in found
    assert ("constraints[1].row", "unknown_row") in found
    assert ("constraints[2].a", "not_an_entity") in found
    assert ("constraints[3].entities[1]", "unknown_entity") in found


def test_unknown_anchor_and_unequal_category_sizes():
    data = puzzle([category("x", ["a", "b"]), category("y", ["c", "d", "e"])], anchor="zzz")
    found = codes(data)
    assert ("categories", "unequal_sizes") in found
    assert ("anchor", "unknown_category") in found


def test_invalid_constraint_parameters():
    data = race(4, [
        con("c1", "same", a="r0", b="r0"),
        con("c2", "same", a="p0", b="p1"),
        con("c3", "offset", a="r0", b="r1", by="place", offset=0),
        con("c4", "offset", a="r0", b="r1", by="place", offset=4),
        con("c5", "before", a="r0", b="r1", by="runner"),
        con("c6", "after", a="r0", b="r1", by="nowhere"),
        con("c7", "fixed", entity="r0", row="r1"),
        con("c8", "all_different", entities=["p0", "p0"]),
    ])
    found = codes(data)
    assert ("constraints[0]", "self_reference") in found
    assert ("constraints[1]", "impossible_same") in found
    assert ("constraints[2].offset", "invalid_offset") in found
    assert ("constraints[3].offset", "invalid_offset") in found
    assert ("constraints[4].by", "category_not_ordered") in found
    assert ("constraints[5].by", "unknown_category") in found
    assert ("constraints[6].entity", "anchor_entity") in found
    assert ("constraints[7].entities", "duplicate_reference") in found


def test_unsupported_constraint_type():
    issues = validate_puzzle(people_pets([con("c1", "xor", a="ann", b="cat")]))
    assert len(issues) == 1
    assert issues[0].path == "constraints[0]"
    assert issues[0].code == "unsupported_type"
    assert "'xor'" in issues[0].message and "truth_count" in issues[0].message


def test_malformed_truth_statements():
    data = people_pets([
        con("t1", "truth_count", min_true=2, max_true=1,
            statements=[{"id": "s1", "claim": {"type": "maybe", "a": "ann", "b": "cat"}}]),
    ])
    found = codes(data)
    assert ("constraints[0].statements[0].claim", "unsupported_type") in found

    bad_counts = people_pets([
        con("t1", "truth_count", min_true=2, max_true=3,
            statements=[{"id": "s1", "speaker": "ghost", "claim": {"type": "same", "a": "ann", "b": "cat"}}]),
    ])
    found = codes(bad_counts)
    assert ("constraints[0].max_true", "invalid_count") in found
    assert ("constraints[0].statements[0].speaker", "unknown_entity") in found

    min_over_max = people_pets([
        con("t1", "truth_count", min_true=1, max_true=0,
            statements=[{"id": "s1", "claim": {"type": "same", "a": "ann", "b": "cat"}}]),
    ])
    assert ("constraints[0]", "invalid_count") in codes(min_over_max)


def test_claims_with_missing_parts():
    # Structural (schema) problems are reported first; reference checks run
    # only once the structure is valid.
    data = race(3, [
        con("c1", "claim", claim={"type": "and", "claims": [{"type": "same", "a": "r0", "b": "p0"}]}),
        con("c2", "claim", claim={"type": "iff", "left": {"type": "same", "a": "r0", "b": "p0"}}),
    ])
    found = codes(data)
    assert ("constraints[0].claim.claims", "too_short") in found
    assert ("constraints[1].claim.right", "missing_field") in found


def test_claims_with_bad_references():
    data = race(3, [
        con("c1", "claim", claim={"type": "not", "claim": {"type": "before", "a": "r0", "b": "ghost", "by": "place"}}),
        con("c2", "claim", claim={"type": "or", "claims": [
            {"type": "same", "a": "r0", "b": "p0"},
            {"type": "adjacent", "a": "r0", "b": "r1", "by": "runner"},
        ]}),
    ])
    found = codes(data)
    assert ("constraints[0].claim.claim.b", "unknown_entity") in found
    assert ("constraints[1].claim.claims[1].by", "category_not_ordered") in found


def test_impossible_same_is_allowed_inside_a_claim():
    # A lie may claim something impossible; that is not a definition error.
    data = race(3, [con("c1", "claim", claim={"type": "not", "claim": {"type": "same", "a": "p0", "b": "p1"}})])
    assert validate_puzzle(data) == []


def test_claim_depth_and_size_limits():
    deep = {"type": "same", "a": "ann", "b": "cat"}
    for _ in range(7):
        deep = {"type": "not", "claim": deep}
    assert ("constraints[0].claim" + ".claim" * 6, "claim_too_deep") in codes(people_pets([con("c1", "claim", claim=deep)]))

    atom = {"type": "same", "a": "ann", "b": "cat"}
    wide = {"type": "and", "claims": [{"type": "and", "claims": [atom] * 8}] * 8}
    assert ("constraints[0].claim", "claim_too_large") in codes(people_pets([con("c1", "claim", claim=wide)]))


def test_schema_level_errors():
    assert codes([1, 2]) == [("", "invalid_type")]
    found = codes(people_pets([{"id": "c1", "a": "ann", "b": "cat"}]))
    assert ("constraints[0]", "missing_type") in found
    found = codes(people_pets([con("c1", "same", a="ann", b="cat", weight=3)]))
    assert ("constraints[0].weight", "unknown_field") in found
    assert ("categories", "too_short") in codes(puzzle([category("x", ["a"])]))
    too_big = puzzle([category("x", [f"a{i}" for i in range(13)]), category("y", [f"b{i}" for i in range(13)])])
    assert ("categories[0].entities", "too_long") in codes(too_big)


def test_identifiers_must_be_plain_names():
    data = people_pets([con("__import__('os').system('x')", "same", a="ann", b="cat")])
    assert ("constraints[0].id", "string_pattern_mismatch") in codes(data)


def test_clue_text_is_display_only():
    code_like = "__import__('os').system('echo pwned')"
    with_text = people_pets([con("c1", "same", a="ann", b="cat", text=code_like)])
    without = people_pets([con("c1", "same", a="ann", b="cat")])
    assert solve(with_text).solutions == solve(without).solutions


def test_parse_puzzle_raises_with_all_issues():
    data = people_pets([con("c1", "same", a="ann", b="x"), con("c2", "same", a="y", b="cat")])
    with pytest.raises(PuzzleValidationError) as excinfo:
        parse_puzzle(data)
    assert len(excinfo.value.issues) == 2
    assert "constraints[0].b" in str(excinfo.value)


def test_solve_rejects_invalid_puzzles():
    with pytest.raises(PuzzleValidationError):
        solve(people_pets([con("c1", "same", a="ann", b="nobody")]))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_solutions": 1},
        {"max_solutions": -5},
        {"max_nodes": 0},
        {"max_time_ms": 0},
        {"max_time_ms": -1},
        {"max_trace_entries": -1},
        {"max_nodes": "lots"},
        {"unknown_limit": 3},
    ],
)
def test_invalid_limits_are_rejected(kwargs):
    with pytest.raises(ValidationError):
        SolverLimits(**kwargs)


def test_puzzles_are_immutable_and_inputs_untouched():
    data = people_pets([con("c1", "same", a="ann", b="cat")])
    snapshot = copy.deepcopy(data)
    parsed = parse_puzzle(data)
    solve(data)
    solve(parsed)
    assert data == snapshot
    with pytest.raises(ValidationError):
        parsed.id = "changed"
