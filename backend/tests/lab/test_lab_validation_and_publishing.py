"""Validation statuses, publication gate, versioning, and privacy."""

import copy
import json

import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import app.services.lab as lab_service
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion
from app.services.publishing import PublishError
from solver import SolverLimits, verify_solution
from solver.examples import BROKEN_ALIBI, GARDEN_PARTY, LOOSE_ENDS, STOLEN_LOCKET
from tests.arena.conftest import reset_and_seed
from tests.lab.conftest import create, lab_content
from tests.solver.test_search import INCONSISTENT_NEEDS_SEARCH, UNIQUE_NEEDS_SEARCH

pytestmark = pytest.mark.integration


def counts(engine):
    with engine.connect() as c:
        return tuple(c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one()
                     for t in ("puzzles", "puzzle_versions", "puzzle_attempts"))


def validate(client, draft, h):
    r = client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# ----------------------------------------------------------------- statuses


def test_unique_puzzle_is_proven_and_shows_the_author_a_verified_solution(client):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="lab-unique"))
    report = validate(client, draft, h)
    s = report["solver"]
    assert report["definition_valid"] and s["status"] == "UNIQUE"
    assert s["proven"] and s["exhaustive"] and s["proven_solution_count"] == 1
    assert s["solution_verified"] is True
    assert s["solution"]["Alice"] == {"person": "Alice", "pet": "Dog", "drink": "Coffee"}
    assert s["limits"]["max_nodes"] == lab_service.LAB_LIMITS.max_nodes
    assert report["eligible_to_publish"] is True and report["publish_blockers"] == []


def test_inconsistent_by_propagation_names_the_contradiction(client):
    draft, h = create(client, lab_content(BROKEN_ALIBI, slug="lab-broken"))
    s = validate(client, draft, h)["solver"]
    assert s["status"] == "INCONSISTENT" and s["proven"] and s["solution"] is None
    assert s["contradiction"] and s["contradiction_clue_ids"]


def test_inconsistent_by_search_says_so(client):
    draft, h = create(client, lab_content(INCONSISTENT_NEEDS_SEARCH, slug="lab-deep-broken"))
    report = validate(client, draft, h)
    assert report["solver"]["status"] == "INCONSISTENT" and report["solver"]["nodes"] > 0
    assert "exhaustive search" in report["solver"]["contradiction"]
    assert any("contradict" in b for b in report["publish_blockers"])


def test_multiple_solutions_give_a_safe_diagnostic(client):
    draft, h = create(client, lab_content(LOOSE_ENDS, slug="lab-loose"))
    report = validate(client, draft, h)
    s = report["solver"]
    assert s["status"] == "MULTIPLE" and s["proven"] and s["proven_solution_count"] is None
    assert s["solution"] is None  # neither solution is revealed
    assert s["ambiguities"] and all(len(a["rows"]) == 2 for a in s["ambiguities"])
    assert report["eligible_to_publish"] is False


def test_resource_limited_search_is_unverified_never_unique(client, monkeypatch):
    monkeypatch.setattr(lab_service, "LAB_LIMITS", SolverLimits(max_solutions=2, max_nodes=1, max_trace_entries=0))
    draft, h = create(client, lab_content(UNIQUE_NEEDS_SEARCH, slug="lab-slow"))
    report = validate(client, draft, h)
    s = report["solver"]
    assert s["status"] == "UNVERIFIED" and s["proven"] is False and s["exhaustive"] is False
    assert s["stop_reason"] == "node_limit" and s["solution"] is None
    assert any("could not finish" in b for b in report["publish_blockers"])


def test_truth_and_lie_drafts_validate(client):
    draft, h = create(client, lab_content(STOLEN_LOCKET, slug="lab-truth", puzzle_type="truth"))
    assert validate(client, draft, h)["solver"]["status"] == "UNIQUE"


def test_publish_blockers_cover_missing_text(client):
    content = lab_content(GARDEN_PARTY, slug="lab-no-text", summary="", instructions="")
    content["clues"][0]["text"] = ""
    draft, h = create(client, content)
    blockers = validate(client, draft, h)["publish_blockers"]
    assert "Clue 1 has no text for players." in blockers
    assert any("summary" in b for b in blockers) and any("instructions" in b for b in blockers)


# ---------------------------------------------------------------- publishing


def test_publishing_a_unique_draft_adds_an_arena_puzzle(client, seeded):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="lab-published"))
    assert client.get("/api/arena/puzzles/lab-published").status_code == 404  # drafts are invisible
    r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h, json={"revision": 1})
    assert r.status_code == 200 and r.json()["outcome"] == "created" and r.json()["version"] == 1
    detail = client.get("/api/arena/puzzles/lab-published").json()
    assert detail["verified"] == "UNIQUE" and len(detail["clues"]) == 4
    with Session(seeded) as s:
        puzzle = s.scalars(select(Puzzle).where(Puzzle.slug == "lab-published")).one()
        version = s.scalars(select(PuzzleVersion).where(PuzzleVersion.puzzle_id == puzzle.id)).one()
        assert puzzle.kind == "arena" and version.validation_status == "UNIQUE"
        assert verify_solution(version.definition, version.solution).valid
    reopened = client.get(f"/api/lab/drafts/{draft['id']}", headers=h).json()
    assert reopened["published_slug"] == "lab-published" and reopened["published_version"] == 1


@pytest.mark.parametrize(
    "definition, slug, patch_limits",
    [(LOOSE_ENDS, "lab-pub-multiple", False), (BROKEN_ALIBI, "lab-pub-broken", False),
     (UNIQUE_NEEDS_SEARCH, "lab-pub-unverified", True)],
    ids=["multiple", "inconsistent", "unverified"],
)
def test_non_unique_drafts_are_refused_and_nothing_is_written(client, seeded, monkeypatch, definition, slug,
                                                              patch_limits):
    if patch_limits:
        monkeypatch.setattr(lab_service, "LAB_LIMITS", SolverLimits(max_solutions=2, max_nodes=1, max_trace_entries=0))
    draft, h = create(client, lab_content(definition, slug=slug))
    before = counts(seeded)
    r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h, json={"revision": 1})
    assert r.status_code == 422 and r.json()["error"]["code"] == "publish_refused"
    assert r.json()["error"]["details"]["blockers"]
    assert counts(seeded) == before
    after = client.get(f"/api/lab/drafts/{draft['id']}", headers=h).json()
    assert after["revision"] == 1 and after["published_slug"] is None


def test_a_failure_inside_publishing_rolls_everything_back(client, seeded, monkeypatch):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="lab-rollback"))
    before = counts(seeded)

    def exploding(session, content, limits=None):
        session.add(Puzzle(slug=content.slug, title="half", summary="s", instructions="i", difficulty="easy",
                           puzzle_type="grid", status="draft", kind="arena"))
        session.flush()
        raise PublishError("simulated failure after a partial write")

    monkeypatch.setattr(lab_service, "upsert_and_publish", exploding)
    r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h, json={"revision": 1})
    assert r.status_code == 422 and "simulated failure" in json.dumps(r.json())
    assert counts(seeded) == before
    assert client.get("/api/arena/puzzles/lab-rollback").status_code == 404


def test_publish_requires_the_current_revision_and_ignores_client_claims(client):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="lab-stale"))
    client.put(f"/api/lab/drafts/{draft['id']}", headers=h, json={"revision": 1, "content": draft["content"]})
    r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h, json={"revision": 1})
    assert r.status_code == 409
    r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h,
                    json={"revision": 2, "status": "UNIQUE", "eligible_to_publish": True})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_slug_conflicts_block_publishing(client):
    for slug, phrase in (("garden-party", "another published puzzle"), ("case-wexcombe-sapphire", "detective case")):
        draft, h = create(client, lab_content(GARDEN_PARTY, slug=slug))
        r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h, json={"revision": 1})
        assert r.status_code == 422
        assert any(phrase in b for b in r.json()["error"]["details"]["blockers"])


# ------------------------------------------------- editing published puzzles


def test_editing_a_published_puzzle_creates_a_new_version_and_keeps_the_old(client, fresh):
    with Session(fresh) as s:
        v1 = s.execute(select(PuzzleVersion.id, PuzzleVersion.definition, PuzzleVersion.clues, PuzzleVersion.solution)
                       .join(Puzzle, Puzzle.id == PuzzleVersion.puzzle_id).where(Puzzle.slug == "garden-party")).one()
        s.add(PuzzleAttempt(puzzle_version_id=v1.id, is_correct=True))
        s.commit()

    r = client.post("/api/lab/drafts/from-puzzle/garden-party")
    assert r.status_code == 201
    draft, h = r.json()["draft"], {"X-Lab-Token": r.json()["token"]}
    assert draft["origin"] == "published" and draft["based_on_slug"] == "garden-party"
    content = copy.deepcopy(draft["content"])
    assert len(content["clues"]) == 4
    content["clues"][0]["text"] = "Alice sneezes whenever a cat is near."
    content = client.put(f"/api/lab/drafts/{draft['id']}", headers=h,
                         json={"revision": 1, "content": content}).json()
    r = client.post(f"/api/lab/drafts/{draft['id']}/publish", headers=h, json={"revision": 2})
    assert r.status_code == 200 and r.json()["outcome"] == "new_version" and r.json()["version"] == 2

    with Session(fresh) as s:
        old = s.execute(select(PuzzleVersion.definition, PuzzleVersion.clues, PuzzleVersion.solution)
                        .where(PuzzleVersion.id == v1.id)).one()
        attempt_version = s.scalar(select(PuzzleAttempt.puzzle_version_id))
    assert (old.definition, old.clues, old.solution) == (v1.definition, v1.clues, v1.solution)  # immutable
    assert attempt_version == v1.id  # earlier attempts still point at version 1
    assert client.get("/api/arena/puzzles/garden-party").json()["version"] == 2
    reset_and_seed(fresh)


def test_outside_production_every_arena_puzzle_is_editable(client):
    slugs = [p["slug"] for p in client.get("/api/lab/editable-puzzles").json()["items"]]
    assert "garden-party" in slugs and not any(s.startswith("case-") for s in slugs)


def test_case_puzzles_cannot_be_opened_in_the_lab(client):
    r = client.post("/api/lab/drafts/from-puzzle/case-wexcombe-sapphire")
    assert r.status_code == 404


# -------------------------------------------------------------------- privacy


def test_drafts_and_reports_never_reach_public_apis(client):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="lab-private"))
    report = validate(client, draft, h)
    solution_rows = json.dumps(report["solver"]["solution"])
    for path in ("/api/arena/puzzles", "/api/cases", "/api/arena/puzzles/lab-private"):
        r = client.get(path)
        assert "lab-private" not in r.text and solution_rows not in r.text
    schemas = client.get("/api/openapi.json").json()["components"]["schemas"]
    for name in ("PuzzleSummary", "PuzzleDetail", "CaseSummary", "CaseDetail"):
        assert not {"solution", "validation", "content", "token"} & set(schemas[name]["properties"])
