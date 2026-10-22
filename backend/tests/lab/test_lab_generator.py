"""The puzzle generator: correctness, minimality, limits, and the endpoint."""

import itertools

import pytest

import app.services.lab_generator as gen
from app.core.errors import AppError
from app.schemas.lab import GenerateRequest
from app.services.lab import formal_definition
from solver import Status
from tests.solver.reference import brute_force_solutions

SMALL = [dict(size=3, categories=2), dict(size=3, categories=3), dict(size=4, categories=3),
         dict(size=4, categories=3, ordered=True), dict(size=3, categories=4, ordered=True)]


@pytest.mark.parametrize("params, seed", list(itertools.product(SMALL, [1, 2, 3])),
                         ids=lambda v: str(v))
def test_generated_puzzles_are_unique_minimal_and_true_to_the_planted_answer(params, seed):
    content, report = gen.generate(GenerateRequest(seed=seed, **params))
    definition = formal_definition(content)
    solutions = brute_force_solutions(definition)
    assert len(solutions) == 1  # independent check of uniqueness
    assert report.final_clues == len(content.clues) <= report.candidate_clues
    assert report.minimal is True
    # Minimal: dropping any single clue leaves more than one solution.
    for i in range(len(definition["constraints"])):
        reduced = dict(definition, constraints=definition["constraints"][:i] + definition["constraints"][i + 1:])
        assert len(brute_force_solutions(reduced)) > 1
    assert content.summary == ""  # the author must write it before publishing
    assert content.puzzle_type == ("ordering" if params.get("ordered") else "grid")


@pytest.mark.parametrize("params", SMALL)
def test_candidate_pool_has_every_true_pairwise_fact(params):
    """The candidate pool covers every cross-category pair exactly once (as "same"
    or "different"), and every candidate is true of the planted answer."""
    import random

    req = GenerateRequest(seed=3, **params)
    rng = random.Random(3)
    cats = gen._categories(req, rng)
    rows = [e["id"] for e in cats[0]["entities"]]
    rows_of = {r: r for r in rows}
    for c in cats[1:]:
        for e, r in zip(c["entities"], rng.sample(rows, len(rows))):
            rows_of[e["id"]] = r
    pool = gen._candidates(cats, rows_of, rng)
    cat_of = {e["id"]: c["id"] for c in cats for e in c["entities"]}
    ids = list(cat_of)
    expected = {frozenset((a, b)) for i, a in enumerate(ids) for b in ids[i + 1:] if cat_of[a] != cat_of[b]}
    pairs = [frozenset((c["a"], c["b"])) for c in pool if c["type"] in ("same", "different")]
    assert sorted(map(sorted, pairs)) == sorted(map(sorted, expected))
    definition = {"id": "x", "categories": cats,
                  "constraints": [{k: v for k, v in c.items() if k != "_text"} | {"id": f"k{i}"} for i, c in enumerate(pool)]}
    from solver import verify_solution
    assert verify_solution(definition, rows_of).valid


def test_same_seed_gives_the_same_puzzle():
    a, _ = gen.generate(GenerateRequest(size=4, categories=3, seed=99))
    b, _ = gen.generate(GenerateRequest(size=4, categories=3, seed=99))
    c, _ = gen.generate(GenerateRequest(size=4, categories=3, seed=100))
    assert a == b and a != c


def test_every_removal_is_rechecked_by_the_solver(monkeypatch):
    calls = []
    real = gen.solve

    def counting(definition, limits):
        calls.append(len(definition["constraints"]))
        return real(definition, limits)

    monkeypatch.setattr(gen, "solve", counting)
    content, report = gen.generate(GenerateRequest(size=3, categories=3, seed=5))
    assert report.solver_calls == len(calls)
    # After the growth phase, there is one check per removal attempt plus a final check.
    assert len(calls) >= report.final_clues + 1


def test_unverified_removal_keeps_the_clue_and_drops_the_minimal_claim(monkeypatch):
    real = gen._Budget.check
    state = {"n": 0}

    def flaky(self, constraints, categories):
        state["n"] += 1
        status = real(self, constraints, categories)
        # Pretend one removal check hit a solver limit.
        return Status.UNVERIFIED if state["n"] == 4 else status

    monkeypatch.setattr(gen._Budget, "check", flaky)
    content, report = gen.generate(GenerateRequest(size=3, categories=3, seed=11))
    assert report.minimal is False and any("minimality is not claimed" in n for n in report.notes)
    assert len(brute_force_solutions(formal_definition(content))) == 1  # still proven unique


@pytest.mark.parametrize("patch", [{"MAX_SOLVER_CALLS": 1}, {"TIME_BUDGET_S": 0.0}])
def test_budgets_produce_a_clear_failure(monkeypatch, patch):
    for name, value in patch.items():
        monkeypatch.setattr(gen, name, value)
    with pytest.raises(AppError) as excinfo:
        gen.generate(GenerateRequest(size=4, categories=3, seed=1))
    assert excinfo.value.code == "generation_failed" and excinfo.value.status_code == 422


@pytest.mark.parametrize("bad", [{"size": 6}, {"size": 2}, {"categories": 5}, {"seed": -1}, {"extra": 1}])
def test_generation_parameters_are_bounded(bad):
    with pytest.raises(ValueError):
        GenerateRequest(**bad)


@pytest.mark.integration
def test_generate_endpoint_returns_a_draft_that_is_not_published(client):
    r = client.post("/api/lab/generate", json={"size": 3, "categories": 3, "seed": 21})
    assert r.status_code == 201
    body = r.json()
    assert body["draft"]["origin"] == "generated" and body["draft"]["published_slug"] is None
    assert body["report"]["seed"] == 21 and body["report"]["minimal"] is True
    slug = body["draft"]["content"]["slug"]
    assert client.get(f"/api/arena/puzzles/{slug}").status_code == 404
    h = {"X-Lab-Token": body["token"]}
    report = client.post(f"/api/lab/drafts/{body['draft']['id']}/validate", headers=h).json()
    assert report["solver"]["status"] == "UNIQUE"
    assert any("summary" in b for b in report["publish_blockers"])  # author must finish it first
    bad = client.post("/api/lab/generate", json={"size": 9})
    assert bad.status_code == 422
