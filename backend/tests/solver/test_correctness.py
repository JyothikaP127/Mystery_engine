import pytest

from solver import Status, solve, verify_solution
from solver.examples import ALL_EXAMPLES, EXPECTED
from tests.solver.builders import category, con, people_pets, puzzle, race
from tests.solver.helpers import assert_matches_reference
from tests.solver.reference import brute_force_solutions

# ------------------------------------------------------------------ examples


@pytest.mark.parametrize("example", ALL_EXAMPLES, ids=lambda p: p["id"])
def test_examples_have_their_documented_outcomes(example):
    expected = EXPECTED[example["id"]]
    result = assert_matches_reference(example)

    assert result.status.value == expected["status"]
    if "solution" in expected:
        assert result.solution is not None
        assert result.solution.assignment == expected["solution"]
    if "total_solutions" in expected:
        assert len(brute_force_solutions(example)) == expected["total_solutions"]


# ------------------------------------------------------------- basic results


def test_unique_puzzle_returns_the_correct_assignment():
    data = people_pets([
        con("c1", "same", a="ann", b="dog"),
        con("c2", "different", a="bo", b="cat"),
    ])
    result = assert_matches_reference(data)
    assert result.status is Status.UNIQUE
    assert result.solution.rows == {
        "ann": {"person": "ann", "pet": "dog"},
        "bo": {"person": "bo", "pet": "fish"},
        "cy": {"person": "cy", "pet": "cat"},
    }
    assert result.proven_solution_count == 1


def test_inconsistent_puzzle():
    data = people_pets([
        con("c1", "same", a="ann", b="cat"),
        con("c2", "same", a="bo", b="cat"),
    ])
    result = assert_matches_reference(data)
    assert result.status is Status.INCONSISTENT
    assert result.solutions == ()
    assert result.proven_solution_count == 0
    assert result.stats.exhaustive


def test_underspecified_puzzle_is_multiple_with_distinct_valid_solutions():
    result = assert_matches_reference(people_pets([con("c1", "different", a="ann", b="cat")]))
    assert result.status is Status.MULTIPLE
    assert len(result.solutions) == 2
    assert result.solutions[0].assignment != result.solutions[1].assignment
    assert result.solution is None  # never presented as "the" answer
    assert result.proven_solution_count is None  # stopped at 2; total not proven


def test_no_constraints_counts_every_permutation():
    result = solve(people_pets(), limits=None)
    assert result.status is Status.MULTIPLE
    assert len(brute_force_solutions(people_pets())) == 6
    assert_matches_reference(people_pets())


def test_fixed_and_excluded_are_respected():
    fixed = people_pets([con("c1", "fixed", entity="fish", row="ann"), con("c2", "fixed", entity="cat", row="bo")])
    result = assert_matches_reference(fixed)
    assert result.solution.assignment["fish"] == "ann"
    assert result.solution.assignment["cat"] == "bo"

    excluded = people_pets([con("c1", "excluded", entity="fish", row="ann"), con("c2", "excluded", entity="fish", row="bo")])
    result = assert_matches_reference(excluded)
    assert all(s.assignment["fish"] == "cy" for s in result.solutions)

    clash = people_pets([con("c1", "fixed", entity="fish", row="ann"), con("c2", "excluded", entity="fish", row="ann")])
    assert assert_matches_reference(clash).status is Status.INCONSISTENT


def test_all_different_across_categories():
    data = puzzle(
        [category("person", ["ann", "bo", "cy"]), category("pet", ["cat", "dog", "fish"]),
         category("hat", ["red", "blue", "green"])],
        [
            con("c1", "all_different", entities=["cat", "red"]),
            con("c2", "all_different", entities=["dog", "blue"]),
            con("c3", "all_different", entities=["fish", "green"]),
            con("c4", "same", a="ann", b="cat"),
            con("c5", "same", a="bo", b="dog"),
        ],
    )
    result = assert_matches_reference(data)
    # cat/red, dog/blue, fish/green can never share a row.
    for s in result.solutions:
        a = s.assignment
        assert a["cat"] != a["red"] and a["dog"] != a["blue"] and a["fish"] != a["green"]


def test_all_different_pigeonhole_contradiction():
    # Three pets must avoid each other's rows but two are forced together.
    data = people_pets([
        con("c1", "all_different", entities=["cat", "ann"]),
        con("c2", "all_different", entities=["cat", "bo"]),
        con("c3", "all_different", entities=["cat", "cy"]),
    ])
    assert assert_matches_reference(data).status is Status.INCONSISTENT


def test_anchor_can_be_any_category():
    data = puzzle(
        [category("pet", ["cat", "dog", "fish"]), category("person", ["ann", "bo", "cy"])],
        [con("c1", "same", a="ann", b="dog"), con("c2", "different", a="bo", b="cat"), con("c3", "fixed", entity="bo", row="fish")],
        anchor="pet",
    )
    result = assert_matches_reference(data)
    assert result.status is Status.UNIQUE
    assert set(result.solution.rows) == {"cat", "dog", "fish"}


# --------------------------------------------------------------- ordering


@pytest.mark.parametrize(
    "constraint, positions",
    [
        # r0's place must satisfy the relation with r1's place.
        (con("o", "before", a="r0", b="r1", by="place"), lambda a, b: a < b),
        (con("o", "after", a="r0", b="r1", by="place"), lambda a, b: a > b),
        (con("o", "adjacent", a="r0", b="r1", by="place"), lambda a, b: abs(a - b) == 1),
        (con("o", "offset", a="r0", b="r1", by="place", offset=2), lambda a, b: b - a == 2),
        (con("o", "offset", a="r0", b="r1", by="place", offset=-1), lambda a, b: b - a == -1),
    ],
    ids=["before", "after", "adjacent", "offset+2", "offset-1"],
)
def test_ordering_relations_mean_what_they_say(constraint, positions):
    data = race(4, [constraint])
    assert_matches_reference(data)
    for s in brute_force_solutions(data):
        place_of = {s[f"p{i}"]: i for i in range(4)}
        assert positions(place_of["r0"], place_of["r1"])


def test_offset_at_the_boundary_forces_both_ends():
    result = assert_matches_reference(race(4, [con("o", "offset", a="r2", b="r0", by="place", offset=3)]))
    for s in result.solutions:
        assert s.assignment["p0"] == "r2" and s.assignment["p3"] == "r0"


def test_conflicting_order_relations_are_inconsistent():
    cycle = race(4, [
        con("o1", "before", a="r0", b="r1", by="place"),
        con("o2", "before", a="r1", b="r2", by="place"),
        con("o3", "before", a="r2", b="r0", by="place"),
    ])
    assert assert_matches_reference(cycle).status is Status.INCONSISTENT

    impossible_gap = race(3, [
        con("o1", "offset", a="r0", b="r1", by="place", offset=2),
        con("o2", "offset", a="r1", b="r2", by="place", offset=1),
    ])
    assert assert_matches_reference(impossible_gap).status is Status.INCONSISTENT


def test_ordering_between_ordered_entities_is_static():
    true_rule = race(3, [con("o", "before", a="p0", b="p2", by="place")])
    false_rule = race(3, [con("o", "after", a="p0", b="p2", by="place")])
    assert len(brute_force_solutions(true_rule)) == 6
    assert_matches_reference(true_rule)
    assert assert_matches_reference(false_rule).status is Status.INCONSISTENT


def test_ordering_through_a_third_category():
    # Positions apply to whatever shares a row: "the cat owner finished
    # right before the dog owner".
    data = puzzle(
        [category("runner", ["ann", "bo", "cy"]), category("pet", ["cat", "dog", "fish"]),
         category("place", ["first", "second", "third"], ordered=True)],
        [
            con("o1", "offset", a="cat", b="dog", by="place", offset=1),
            con("o2", "same", a="fish", b="first"),
            con("o3", "same", a="ann", b="third"),
            con("o4", "different", a="bo", b="cat"),
        ],
    )
    result = assert_matches_reference(data)
    assert result.status is Status.UNIQUE


def test_ordering_by_the_anchor_category():
    data = puzzle(
        [category("day", ["mon", "tue", "wed"], ordered=True), category("task", ["cook", "wash", "shop"])],
        [con("o1", "before", a="shop", b="cook", by="day"), con("o2", "adjacent", a="wash", b="shop", by="day"),
         con("o3", "different", a="wash", b="mon")],
    )
    assert assert_matches_reference(data).status is Status.UNIQUE


def test_same_row_never_satisfies_an_ordering():
    # r0 and p1 share a row, so "r0 before p1" compares a position with itself.
    data = race(3, [con("s", "same", a="r0", b="p1"), con("o", "before", a="r0", b="p1", by="place")])
    assert assert_matches_reference(data).status is Status.INCONSISTENT


# ---------------------------------------------------------- truth and lies

SUSPECTS = [category("suspect", ["ava", "ben", "cal"]), category("role", ["thief", "lookout", "bystander"])]


def stmt(sid, claim, speaker=None):
    return {"id": sid, "speaker": speaker, "claim": claim}


def test_truth_count_exactly_one_true():
    result = assert_matches_reference(puzzle(SUSPECTS, [
        con("t", "truth_count", min_true=1, max_true=1, statements=[
            stmt("s1", {"type": "same", "a": "ben", "b": "thief"}, "ava"),
            stmt("s2", {"type": "different", "a": "ben", "b": "thief"}, "ben"),
            stmt("s3", {"type": "different", "a": "ava", "b": "thief"}, "cal"),
        ]),
    ]))
    for s in result.solutions:
        assert s.assignment["thief"] == "ava"


@pytest.mark.parametrize("low, high", [(0, 0), (0, 1), (1, 2), (2, 2), (3, 3), (0, 3)])
def test_truth_count_ranges(low, high):
    statements = [
        stmt("s1", {"type": "same", "a": "ava", "b": "thief"}),
        stmt("s2", {"type": "same", "a": "ben", "b": "lookout"}),
        stmt("s3", {"type": "or", "claims": [
            {"type": "same", "a": "cal", "b": "thief"},
            {"type": "same", "a": "cal", "b": "lookout"},
        ]}),
    ]
    assert_matches_reference(puzzle(SUSPECTS, [con("t", "truth_count", min_true=low, max_true=high, statements=statements)]))


def test_knights_and_knaves_style_statements():
    # Each suspect tells the truth exactly when they are not the thief.
    def honest_iff(speaker, claim):
        return con(f"k_{speaker}", "claim", claim={
            "type": "iff",
            "left": {"type": "different", "a": speaker, "b": "thief"},
            "right": claim,
        })

    data = puzzle(SUSPECTS, [
        honest_iff("ava", {"type": "same", "a": "ben", "b": "thief"}),
        honest_iff("ben", {"type": "same", "a": "cal", "b": "lookout"}),
        honest_iff("cal", {"type": "not", "claim": {"type": "same", "a": "cal", "b": "thief"}}),
    ])
    result = assert_matches_reference(data)
    for s in result.solutions:
        assert verify_solution(data, s.assignment).valid


def test_claims_combine_and_or_not_and_order():
    data = race(4, [
        con("c1", "claim", claim={"type": "or", "claims": [
            {"type": "same", "a": "r0", "b": "p0"},
            {"type": "and", "claims": [
                {"type": "adjacent", "a": "r1", "b": "r2", "by": "place"},
                {"type": "not", "claim": {"type": "before", "a": "r3", "b": "r1", "by": "place"}},
            ]},
        ]}),
        con("c2", "claim", claim={"type": "iff",
                                  "left": {"type": "same", "a": "r1", "b": "p3"},
                                  "right": {"type": "offset", "a": "r0", "b": "r3", "by": "place", "offset": 1}}),
    ])
    assert_matches_reference(data)


def test_a_lie_can_state_something_impossible():
    data = puzzle(SUSPECTS, [
        con("t", "truth_count", min_true=0, max_true=0, statements=[
            stmt("s1", {"type": "same", "a": "thief", "b": "lookout"}),  # can never be true
            stmt("s2", {"type": "same", "a": "ava", "b": "thief"}),
        ]),
    ])
    result = assert_matches_reference(data)
    assert all(s.assignment["thief"] != "ava" for s in result.solutions)


# ---------------------------------------------------------- verification


def test_verify_solution_rejects_bad_assignments():
    data = people_pets([con("c1", "same", a="ann", b="dog")])
    good = {"ann": "ann", "bo": "bo", "cy": "cy", "dog": "ann", "cat": "bo", "fish": "cy"}
    assert verify_solution(data, good).valid

    cases = {
        "missing": {k: v for k, v in good.items() if k != "fish"},
        "unknown row": {**good, "fish": "nobody"},
        "extra entity": {**good, "ghost": "ann"},
        "anchor moved": {**good, "ann": "bo"},
        "two pets in a row": {**good, "fish": "bo"},
        "clue broken": {**good, "dog": "bo", "cat": "ann"},
    }
    for label, assignment in cases.items():
        check = verify_solution(data, assignment)
        assert not check.valid, label
        assert check.violations, label
    assert verify_solution(data, cases["clue broken"]).failed_constraint_ids == ("c1",)
    assert verify_solution(data, cases["missing"]).failed_constraint_ids == ()
    assert verify_solution(data, good).failed_constraint_ids == ()
