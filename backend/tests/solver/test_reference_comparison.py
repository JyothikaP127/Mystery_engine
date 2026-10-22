"""Solver vs. independent brute force on many random small puzzles.

The generator covers every constraint and claim type, ordered and unordered
categories, and sizes 2-4. Seeds are fixed, so failures are reproducible.
"""

import pytest

from solver import validate_puzzle
from tests.solver.generator import random_puzzles
from tests.solver.helpers import assert_matches_reference

RANDOM_PUZZLES = random_puzzles(250, seed=2024)


def test_generator_produces_valid_and_varied_puzzles():
    types = {c["type"] for p in RANDOM_PUZZLES for c in p["constraints"]}
    assert types == {"same", "different", "fixed", "excluded", "all_different",
                     "before", "after", "adjacent", "offset", "claim", "truth_count"}
    assert all(validate_puzzle(p) == [] for p in RANDOM_PUZZLES)


@pytest.mark.parametrize("data", RANDOM_PUZZLES, ids=lambda p: p["id"])
def test_solver_agrees_with_brute_force(data):
    assert_matches_reference(data)
