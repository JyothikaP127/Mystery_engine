"""Seeding, versioning, and the UNIQUE-only publishing gate (real PostgreSQL)."""

import copy
import dataclasses

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.content.arena_puzzles import ARENA_PUZZLES
from app.content.detective_cases import DETECTIVE_CASES
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion
from app.seed import seed_puzzles
from app.services.publishing import (
    PublishError,
    PuzzleContent,
    publish_version,
    split_definition,
    upsert_and_publish,
)
from solver import SolverLimits, Status, parse_puzzle, solve
from solver.examples import BROKEN_ALIBI, GARDEN_PARTY, LOOSE_ENDS
from tests.solver.test_search import UNIQUE_NEEDS_SEARCH

pytestmark = pytest.mark.integration


def counts(engine) -> tuple[int, int, int]:
    with engine.connect() as c:
        return tuple(c.execute(text(f"SELECT count(*) FROM {t}")).scalar_one()
                     for t in ("puzzles", "puzzle_versions", "puzzle_attempts"))


def content_for(definition, slug="extra", **overrides) -> PuzzleContent:
    base = dict(slug=slug, title="Extra", summary="s", instructions="i", difficulty="easy",
                puzzle_type="grid", definition=definition)
    base.update(overrides)
    return PuzzleContent(**base)


def with_text(definition):
    d = copy.deepcopy(definition)
    for c in d["constraints"]:
        c.setdefault("text", f"Clue {c['id']}.")
    return d


def test_seed_publishes_every_puzzle_as_proven_unique(fresh):
    with Session(fresh) as s:
        rows = s.execute(select(Puzzle.slug, Puzzle.kind, Puzzle.status, PuzzleVersion.validation_status,
                                PuzzleVersion.solution, PuzzleVersion.validation_stats)
                         .join(PuzzleVersion, (PuzzleVersion.puzzle_id == Puzzle.id)
                               & (PuzzleVersion.version == Puzzle.published_version))).all()
    assert {r.slug for r in rows if r.kind == "arena"} == {c.slug for c in ARENA_PUZZLES}
    assert {r.slug for r in rows if r.kind == "case"} == {c.puzzle_slug for c in DETECTIVE_CASES}
    for r in rows:
        assert r.status == "published" and r.validation_status == "UNIQUE"
        assert r.solution and r.validation_stats["exhaustive"] is True


def test_seeding_twice_changes_nothing(fresh):
    before = counts(fresh)
    with Session(fresh) as s:
        assert set(seed_puzzles(s).values()) == {"unchanged"}
        s.commit()
    assert counts(fresh) == before


def test_reseeding_keeps_attempts(fresh):
    with Session(fresh) as s:
        version_id = s.scalar(select(PuzzleVersion.id).limit(1))
        s.add_all([PuzzleAttempt(puzzle_version_id=version_id, is_correct=False) for _ in range(3)])
        s.commit()
        seed_puzzles(s)
        s.commit()
    assert counts(fresh)[2] == 3


def test_changed_content_becomes_a_new_version(fresh):
    original = ARENA_PUZZLES[0]
    changed_def = copy.deepcopy(original.definition)
    changed_def["constraints"][0]["text"] = "Alice sneezes near cats."
    changed = dataclasses.replace(original, definition=changed_def, title="The Garden Party (revised)")
    with Session(fresh) as s:
        v1_id = s.scalar(select(PuzzleVersion.id).join(Puzzle, PuzzleVersion.puzzle_id == Puzzle.id)
                         .where(Puzzle.slug == original.slug))
        s.add(PuzzleAttempt(puzzle_version_id=v1_id, is_correct=True))
        s.commit()
        assert upsert_and_publish(s, changed) == "new_version"
        s.commit()
        puzzle = s.scalars(select(Puzzle).where(Puzzle.slug == original.slug)).one()
        assert puzzle.published_version == 2 and puzzle.title.endswith("(revised)")
        assert s.scalar(select(func.count()).select_from(PuzzleVersion).where(PuzzleVersion.puzzle_id == puzzle.id)) == 2
        assert s.scalar(select(func.count()).select_from(PuzzleAttempt)) == 1  # v1 attempts kept
        # Re-seeding the original content re-publishes version 1 without duplicating it.
        assert upsert_and_publish(s, original) == "republished"
        s.commit()
        assert s.scalars(select(Puzzle).where(Puzzle.slug == original.slug)).one().published_version == 1


@pytest.mark.parametrize(
    "definition, limits, expected",
    [
        (LOOSE_ENDS, None, "MULTIPLE"),
        (BROKEN_ALIBI, None, "INCONSISTENT"),
        (UNIQUE_NEEDS_SEARCH, SolverLimits(max_nodes=1, max_trace_entries=0), "UNVERIFIED"),
    ],
    ids=["multiple", "inconsistent", "unverified"],
)
def test_only_unique_puzzles_can_be_published(fresh, definition, limits, expected):
    before = counts(fresh)
    content = content_for(with_text(definition))
    with Session(fresh) as s:
        with pytest.raises(PublishError, match=expected):
            if limits is None:
                upsert_and_publish(s, content)
            else:
                upsert_and_publish(s, content, limits)
        s.rollback()
    assert counts(fresh) == before


def test_publish_gate_rejects_non_unique_versions_directly():
    puzzle = Puzzle(id=1, slug="x", status="draft")
    for status, solution in (("MULTIPLE", None), ("UNVERIFIED", None), ("UNIQUE", None)):
        version = PuzzleVersion(puzzle_id=1, version=1, validation_status=status, solution=solution)
        with pytest.raises(PublishError):
            publish_version(puzzle, version)
    assert puzzle.status == "draft" and puzzle.published_version is None


def test_failed_seed_writes_nothing(fresh):
    before = counts(fresh)
    bad = content_for(with_text(LOOSE_ENDS), slug="bad-one")
    with Session(fresh) as s:
        with pytest.raises(PublishError):
            seed_puzzles(s, ARENA_PUZZLES + (bad,))
        s.rollback()
    assert counts(fresh) == before


def test_invalid_content_is_refused(fresh):
    with Session(fresh) as s:
        with pytest.raises(PublishError, match="no clue text"):
            upsert_and_publish(s, content_for(LOOSE_ENDS))  # constraint without display text
        s.rollback()
        broken = with_text(GARDEN_PARTY)
        broken["constraints"][0]["b"] = "unicorn"
        with pytest.raises(PublishError, match="invalid definition"):
            upsert_and_publish(s, content_for(broken))
        with pytest.raises(PublishError, match="difficulty"):
            upsert_and_publish(s, content_for(with_text(GARDEN_PARTY), difficulty="extreme"))


def test_stored_definition_parses_back_to_the_same_puzzle(fresh):
    for content in ARENA_PUZZLES:
        formal, clues = split_definition(content.definition)
        with Session(fresh) as s:
            stored = s.scalar(select(PuzzleVersion.definition)
                              .join(Puzzle, PuzzleVersion.puzzle_id == Puzzle.id).where(Puzzle.slug == content.slug))
        assert parse_puzzle(stored) == parse_puzzle(formal)
        assert all("text" not in c for c in stored["constraints"])  # display text lives in clues
        assert solve(stored).status is Status.UNIQUE
        assert [c["id"] for c in clues] == [c["id"] for c in content.definition["constraints"]]


def test_database_constraints_protect_integrity(fresh):
    statements = [
        "INSERT INTO puzzles (slug, title, summary, instructions, difficulty, puzzle_type, status) "
        "VALUES ('x-1', 't', 's', 'i', 'easy', 'grid', 'published')",                      # published w/o version
        "INSERT INTO puzzles (slug, title, summary, instructions, difficulty, puzzle_type) "
        "VALUES ('Bad Slug', 't', 's', 'i', 'easy', 'grid')",                                # slug format
        "INSERT INTO puzzles (slug, title, summary, instructions, difficulty, puzzle_type) "
        "VALUES ('x-2', 't', 's', 'i', 'brutal', 'grid')",                                   # difficulty
        "UPDATE puzzles SET published_version = 99 WHERE slug = 'garden-party'",            # no such version
        "UPDATE puzzle_versions SET validation_status = 'PROBABLY' WHERE id = 1",
    ]
    for sql in statements:
        with pytest.raises(IntegrityError):
            with fresh.begin() as conn:
                conn.execute(text(sql))
