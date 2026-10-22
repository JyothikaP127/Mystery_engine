"""Case seeding, versioning, integrity checks, and the UNIQUE-only gate."""

import copy
import dataclasses

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.content.detective_cases import DETECTIVE_CASES, HALVARD, WEXCOMBE
from app.main import create_app
from app.models.case import Case, CaseVersion
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion
from app.seed import seed_cases
from app.services.arena import clear_hint_cache
from app.services.case_publishing import publish_case_version, upsert_and_publish_case, validate_case
from app.services.publishing import PublishError, split_definition
from solver import SolverLimits, parse_puzzle
from tests.arena.conftest import attempt_count, reset_and_seed, solution_of
from tests.conftest import make_settings


def counts(engine):
    with engine.connect() as c:
        return tuple(c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one()
                     for t in ("cases", "case_versions", "puzzles", "puzzle_versions", "puzzle_attempts"))


def edited(case, *, definition=None, dossier=None, slug=None):
    return dataclasses.replace(case, definition=definition or case.definition, dossier=dossier or case.dossier,
                               slug=slug or case.slug)


# --------------------------------------------------------- validation (unit)


def formal_of(case):
    return parse_puzzle(split_definition(case.definition)[0])


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda d: d["suspects"].pop(), "suspects must be exactly"),
        (lambda d: d["evidence"][0].update(constraint_ids=["zz"]), "unknown constraint"),
        (lambda d: d["evidence"][0].update(constraint_ids=[]), "without supporting evidence"),
        (lambda d: d["evidence"][0].update(event_ids=["nope"]), "unknown event"),
        (lambda d: d["evidence"][0].update(suspect_ids=["nobody"]), "unknown suspect"),
        (lambda d: d["timeline"][0].update(location_id="atlantis"), "unknown location"),
        (lambda d: d["relationships"].append({"a": "priya", "b": "priya", "kind": "x", "description": "y"}),
         "two different suspects"),
        (lambda d: d["questions"].pop(), "questions must cover"),
        (lambda d: d["culprit"].update(entity="ballroom"), "culprit must name"),
        (lambda d: d.update(secret_answer="priya"), "invalid dossier"),
        (lambda d: d["evidence"].append(copy.deepcopy(d["evidence"][0])), "duplicate evidence"),
    ],
    ids=["suspects", "bad-constraint-ref", "uncovered-constraint", "bad-event", "bad-suspect", "bad-location",
         "self-relationship", "questions", "culprit", "unknown-field", "duplicate-evidence"],
)
def test_dossier_integrity_is_enforced(mutate, message):
    dossier = copy.deepcopy(WEXCOMBE.dossier)
    mutate(dossier)
    with pytest.raises(PublishError, match=message):
        validate_case(edited(WEXCOMBE, dossier=dossier), formal_of(WEXCOMBE))


@pytest.mark.parametrize("case", DETECTIVE_CASES, ids=lambda c: c.slug)
def test_shipped_cases_pass_validation(case):
    validate_case(case, formal_of(case))


# ------------------------------------------------------ seeding (integration)



@pytest.mark.integration
def test_seeding_is_idempotent_and_keeps_attempts(fresh):
    before = counts(fresh)
    with Session(fresh) as s:
        version_id = s.scalar(select(CaseVersion.puzzle_version_id).limit(1))
        s.add(PuzzleAttempt(puzzle_version_id=version_id, is_correct=False))
        s.commit()
        assert set(seed_cases(s).values()) == {"unchanged"}
        s.commit()
    after = counts(fresh)
    assert after[:4] == before[:4] and after[4] == before[4] + 1


@pytest.mark.integration
def test_dossier_change_makes_a_new_case_version_on_the_same_puzzle(fresh):
    dossier = copy.deepcopy(WEXCOMBE.dossier)
    dossier["premise"] += " It had been raining since noon."
    with Session(fresh) as s:
        assert upsert_and_publish_case(s, edited(WEXCOMBE, dossier=dossier)) == "new_version"
        s.commit()
        case = s.scalars(select(Case).where(Case.slug == WEXCOMBE.slug)).one()
        versions = s.scalars(select(CaseVersion).where(CaseVersion.case_id == case.id).order_by(CaseVersion.version)).all()
        assert case.published_version == 2 and len(versions) == 2
        assert versions[0].puzzle_version_id == versions[1].puzzle_version_id
        assert upsert_and_publish_case(s, WEXCOMBE) == "republished"
        s.commit()
        assert s.scalars(select(Case).where(Case.slug == WEXCOMBE.slug)).one().published_version == 1


@pytest.mark.integration
def test_formal_change_makes_new_puzzle_and_case_versions(fresh):
    definition = copy.deepcopy(WEXCOMBE.definition)
    definition["constraints"][0]["text"] = "Mrs Pell held Tobias by the collar at 22:00."
    with Session(fresh) as s:
        assert upsert_and_publish_case(s, edited(WEXCOMBE, definition=definition)) == "new_version"
        s.commit()
        puzzle = s.scalars(select(Puzzle).where(Puzzle.slug == WEXCOMBE.puzzle_slug)).one()
        assert puzzle.published_version == 2 and puzzle.kind == "case"


def _without(case, cid):
    """Drop a constraint and the evidence's reference to it (keeps the dossier valid)."""
    definition = copy.deepcopy(case.definition)
    definition["constraints"] = [c for c in definition["constraints"] if c["id"] != cid]
    dossier = copy.deepcopy(case.dossier)
    for e in dossier["evidence"]:
        e["constraint_ids"] = [x for x in e.get("constraint_ids", []) if x != cid]
    return definition, dossier


@pytest.mark.integration
@pytest.mark.parametrize("variant", ["multiple", "inconsistent", "unverified"])
def test_only_unique_cases_are_published(fresh, variant):
    if variant == "multiple":
        definition, dossier = _without(WEXCOMBE, "c6")
        content, limits = edited(WEXCOMBE, definition=definition, dossier=dossier, slug="loose-case"), None
        expected = "MULTIPLE"
    elif variant == "inconsistent":
        definition = copy.deepcopy(WEXCOMBE.definition)
        definition["constraints"].append({"id": "c9", "type": "same", "a": "tobias", "b": "terrace",
                                          "text": "Tobias was on the terrace."})
        dossier = copy.deepcopy(WEXCOMBE.dossier)
        dossier["evidence"][0]["constraint_ids"] = ["c1", "c9"]
        content, limits = edited(WEXCOMBE, definition=definition, dossier=dossier, slug="broken-case"), None
        expected = "INCONSISTENT"
    else:
        content = edited(HALVARD, slug="rushed-case")  # Halvard needs search beyond forced steps
        limits, expected = SolverLimits(max_nodes=1, max_trace_entries=0), "UNVERIFIED"
    before = counts(fresh)
    with Session(fresh) as s:
        with pytest.raises(PublishError, match=expected):
            if limits is None:
                upsert_and_publish_case(s, content)
            else:
                upsert_and_publish_case(s, content, limits)
        s.rollback()
    assert counts(fresh) == before


@pytest.mark.integration
def test_case_gate_rejects_arena_or_unproven_puzzles(fresh):
    with Session(fresh) as s:
        case = s.scalars(select(Case).where(Case.slug == WEXCOMBE.slug)).one()
        arena_version = s.scalar(select(PuzzleVersion.id).join(Puzzle, Puzzle.id == PuzzleVersion.puzzle_id)
                                 .where(Puzzle.kind == "arena").limit(1))
        bogus = CaseVersion(case_id=case.id, version=9, puzzle_version_id=arena_version, dossier={}, content_hash="x")
        with pytest.raises(PublishError, match="not a case puzzle"):
            publish_case_version(s, case, bogus)
        s.rollback()


@pytest.mark.integration
def test_database_constraints_protect_cases(fresh):
    for sql in (
        "INSERT INTO cases (slug, title, summary, setting, difficulty, status) "
        "VALUES ('x', 't', 's', 'z', 'easy', 'published')",
        "UPDATE cases SET published_version = 42 WHERE slug = 'marlow-ledger'",
        "DELETE FROM puzzle_versions WHERE id IN (SELECT puzzle_version_id FROM case_versions)",
        "UPDATE puzzles SET kind = 'mystery' WHERE id = 1",
    ):
        with pytest.raises(IntegrityError):
            with fresh.begin() as conn:
                conn.execute(text(sql))


# ----------------------------------------------------------- failures


@pytest.mark.integration
def test_corrupt_dossier_is_reported_safely(fresh, db_url):
    with fresh.begin() as conn:
        conn.execute(text("UPDATE case_versions SET dossier = '{\"premise\": 5}' "
                          "WHERE case_id = (SELECT id FROM cases WHERE slug = 'halvard-station')"))
    clear_hint_cache()
    with TestClient(create_app(make_settings(database_url=db_url))) as client:
        r = client.get("/api/cases/halvard-station")
        assert r.status_code == 503 and r.json()["error"]["code"] == "case_unavailable"
        assert client.get("/api/cases/marlow-ledger").status_code == 200
    reset_and_seed(fresh)


@pytest.mark.integration
def test_database_outage_returns_503(unreachable_db_client):
    for path in ("/api/cases", "/api/cases/marlow-ledger"):
        r = unreachable_db_client.get(path)
        assert r.status_code == 503 and r.json()["error"]["code"] == "database_unavailable"


@pytest.mark.integration
def test_failed_commit_on_accusation_writes_nothing(fresh, db_url, monkeypatch):
    solution = solution_of(fresh, WEXCOMBE.puzzle_slug)
    before = attempt_count(fresh)
    real_commit = Session.commit

    def failing(self):
        raise OperationalError("COMMIT", {}, Exception("connection reset"))

    with TestClient(create_app(make_settings(database_url=db_url))) as client:
        monkeypatch.setattr(Session, "commit", failing)
        r = client.post("/api/cases/wexcombe-sapphire/accuse", json={"version": 1, "assignment": solution})
        assert r.status_code == 503 and "connection reset" not in r.text
        monkeypatch.setattr(Session, "commit", real_commit)
        assert attempt_count(fresh) == before
        assert client.post("/api/cases/wexcombe-sapphire/accuse",
                           json={"version": 1, "assignment": solution}).json()["correct"] is True
