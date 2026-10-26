"""Unpublishing: owners take their own Arena puzzles out of every public API.

Runs the production Lab (signed-in authors only), plus the operator tool and
seeding, on the disposable *_test database.
"""

import io
from contextlib import redirect_stdout

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import moderation
from app.main import create_app
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion
from app.seed import seed_puzzles
from tests.accounts.conftest import RELAXED, register
from tests.accounts.test_lab_public import ORIGIN, _create, _publish, browser, public_app  # noqa: F401
from tests.arena.conftest import reset_and_seed, solution_of
from tests.conftest import make_settings
from tests.lab.conftest import lab_content
from solver.examples import GARDEN_PARTY

pytestmark = pytest.mark.integration


def _published(acct, slug):
    draft = _create(acct.client, acct.h, lab_content(GARDEN_PARTY, slug=slug)).json()["draft"]
    r = _publish(acct.client, draft, acct.h)
    assert r.status_code == 200 and r.json()["outcome"] == "created", r.text
    return draft


def _unpublish(client, slug, headers):
    return client.post(f"/api/lab/published/{slug}/unpublish", headers=headers)


def _row(engine, slug) -> Puzzle:
    with Session(engine) as s:
        return s.scalars(select(Puzzle).where(Puzzle.slug == slug)).one()


def _statuses(engine) -> dict[str, str]:
    with Session(engine) as s:
        return dict(s.execute(select(Puzzle.slug, Puzzle.status)).all())


def _assert_public(client, slug, visible: bool):
    listed = [p["slug"] for p in client.get("/api/arena/puzzles?limit=50").json()["items"]]
    assert (slug in listed) is visible
    assert client.get(f"/api/arena/puzzles/{slug}").status_code == (200 if visible else 404)
    assert (client.post(f"/api/arena/puzzles/{slug}/hint", json={"version": 1}).status_code == 200) is visible


def test_the_owner_unpublishes_and_it_leaves_every_public_route(browser, engine):
    acct = register(browser())
    draft = _published(acct, "unpub-mine")
    anon = browser()
    answer = solution_of(engine, "unpub-mine")
    assert anon.post("/api/arena/puzzles/unpub-mine/check", json={"version": 1, "assignment": answer}).json()["correct"]
    before = _statuses(engine)

    r = _unpublish(acct.client, "unpub-mine", acct.h)
    assert r.status_code == 200 and r.json()["outcome"] == "unpublished"
    _assert_public(anon, "unpub-mine", visible=False)
    check = anon.post("/api/arena/puzzles/unpub-mine/check", json={"version": 1, "assignment": answer})
    assert check.status_code == 404
    listing = anon.get("/api/arena/puzzles")
    assert listing.headers["cache-control"] == "no-cache"  # caches must revalidate, so nothing stale lingers

    row = _row(engine, "unpub-mine")
    assert row.status == "unpublished" and row.unpublished_by_id == acct.user["id"] and row.unpublished_at
    assert row.owner_id == acct.user["id"] and row.published_version == 1
    with Session(engine) as s:  # nothing deleted
        assert s.scalar(select(func.count()).select_from(PuzzleVersion).where(PuzzleVersion.puzzle_id == row.id)) == 1
        assert s.scalar(select(func.count()).select_from(PuzzleAttempt).join(PuzzleVersion)
                        .where(PuzzleVersion.puzzle_id == row.id)) == 1
    assert {k: v for k, v in _statuses(engine).items() if k != "unpub-mine"} == {
        k: v for k, v in before.items() if k != "unpub-mine"}  # nothing else changed
    opened = acct.client.get(f"/api/lab/drafts/{draft['id']}").json()
    assert opened["published_slug"] == "unpub-mine" and opened["published_live"] is False


def test_repeating_it_is_safe(browser, engine):
    acct = register(browser())
    _published(acct, "unpub-twice")
    assert _unpublish(acct.client, "unpub-twice", acct.h).json()["outcome"] == "unpublished"
    first = _row(engine, "unpub-twice").unpublished_at
    again = _unpublish(acct.client, "unpub-twice", acct.h)
    assert again.status_code == 200 and again.json()["outcome"] == "already_unpublished"
    assert _row(engine, "unpub-twice").unpublished_at == first


def test_anonymous_csrf_and_origin_checks(browser, engine):
    acct = register(browser())
    _published(acct, "unpub-guarded")
    anon = browser()
    r = _unpublish(anon, "unpub-guarded", {})
    assert r.status_code == 401
    assert _unpublish(acct.client, "unpub-guarded", {}).status_code == 403  # no CSRF token
    foreign = _unpublish(acct.client, "unpub-guarded", {**acct.h, "Origin": "https://evil.example"})
    assert foreign.status_code == 403 and foreign.json()["error"]["code"] == "origin_not_allowed"
    assert _row(engine, "unpub-guarded").status == "published"
    _assert_public(anon, "unpub-guarded", visible=True)


def test_nobody_else_can_unpublish_anything(browser, engine):
    alice, bob = register(browser()), register(browser())
    _published(alice, "unpub-alices")
    for slug in ("unpub-alices", "garden-party", "case-wexcombe-sapphire", "no-such-puzzle"):
        r = _unpublish(bob.client, slug, bob.h)
        assert r.status_code == 404 and r.json()["error"]["code"] == "puzzle_not_found", slug
    assert _unpublish(alice.client, "garden-party", alice.h).status_code == 404  # built-in: no owner
    assert _unpublish(bob.client, "Not A Slug", bob.h).status_code == 422
    statuses = _statuses(engine)
    assert statuses["unpub-alices"] == statuses["garden-party"] == statuses["case-wexcombe-sapphire"] == "published"


def test_deleting_the_draft_keeps_ownership(browser, engine):
    acct = register(browser())
    draft = _published(acct, "unpub-orphan-draft")
    assert acct.client.delete(f"/api/lab/drafts/{draft['id']}", headers=acct.h).status_code == 204
    assert _row(engine, "unpub-orphan-draft").status == "published"  # deleting a draft never unpublishes
    editable = [p["slug"] for p in acct.client.get("/api/lab/editable-puzzles").json()["items"]]
    assert "unpub-orphan-draft" in editable
    assert _unpublish(acct.client, "unpub-orphan-draft", acct.h).json()["outcome"] == "unpublished"


def test_deleting_the_account_leaves_an_ownerless_published_puzzle(browser, engine):
    acct = register(browser())
    _published(acct, "unpub-ownerless")
    r = acct.client.post("/api/account/delete", json={"password": acct.password, "confirm": "delete my account"},
                         headers=acct.h)
    assert r.status_code == 204, r.text
    row = _row(engine, "unpub-ownerless")
    assert row.owner_id is None and row.status == "published"
    other = register(browser())
    assert _unpublish(other.client, "unpub-ownerless", other.h).status_code == 404  # operator tool only


def test_publishing_the_draft_again_restores_it(browser, engine):
    acct = register(browser())
    draft = _published(acct, "unpub-restore")
    _unpublish(acct.client, "unpub-restore", acct.h)
    current = acct.client.get(f"/api/lab/drafts/{draft['id']}").json()
    r = _publish(acct.client, current, acct.h)
    assert r.status_code == 200 and r.json()["outcome"] == "republished"
    _assert_public(browser(), "unpub-restore", visible=True)
    assert acct.client.get(f"/api/lab/drafts/{draft['id']}").json()["published_live"] is True


def test_the_endpoint_is_off_with_the_lab(seeded, db_url):
    off = create_app(make_settings(database_url=db_url, app_env="production", cors_origins=ORIGIN, **RELAXED))
    with TestClient(off, base_url=ORIGIN) as c:
        acct = register(c)
        assert _unpublish(c, "garden-party", acct.h).status_code == 404


# ------------------------------------------------- operator tool and seeding


def _moderate(engine, *argv) -> str:
    buffer = io.StringIO()
    with Session(engine) as s, redirect_stdout(buffer):
        moderation.run(s, list(argv))
    return buffer.getvalue()


@pytest.fixture
def reseeded(engine):
    reset_and_seed(engine)
    yield engine
    reset_and_seed(engine)


def test_operator_unpublish_is_a_dry_run_without_yes(reseeded):
    out = _moderate(reseeded, "unpublish", "bakery-rush", "--reason", "Testing")
    assert "Would unpublish" in out and _row(reseeded, "bakery-rush").status == "published"


def test_operator_unpublish_survives_reseeding_and_can_be_restored(reseeded):
    before = _statuses(reseeded)
    out = _moderate(reseeded, "unpublish", "bakery-rush", "--reason", "Wrong clue wording", "--yes")
    assert "Unpublished" in out
    row = _row(reseeded, "bakery-rush")
    assert row.status == "unpublished" and row.unpublished_by_id is None
    assert row.unpublished_reason == "Operator: Wrong clue wording"
    assert "bakery-rush" in _moderate(reseeded, "list-unpublished")

    with Session(reseeded) as s:  # a deploy or restart re-runs the seed
        outcomes = seed_puzzles(s)
        s.commit()
    assert outcomes["bakery-rush"] == "kept_unpublished"
    assert _row(reseeded, "bakery-rush").status == "unpublished"

    assert "Restored" in _moderate(reseeded, "restore", "bakery-rush", "--yes")
    assert _statuses(reseeded) == before


def test_operator_tool_refuses_case_puzzles_and_unknown_slugs(reseeded):
    for slug in ("case-wexcombe-sapphire", "no-such-puzzle"):
        with pytest.raises(SystemExit, match="No Arena puzzle"):
            _moderate(reseeded, "unpublish", slug, "--reason", "x", "--yes")
    assert _row(reseeded, "case-wexcombe-sapphire").status == "published"


def test_the_database_refuses_inconsistent_unpublished_rows(reseeded):
    with pytest.raises(Exception, match="unpublished_is_arena_with_history"):
        with reseeded.begin() as conn:
            conn.execute(text("UPDATE puzzles SET status = 'unpublished' WHERE slug = 'case-wexcombe-sapphire'"))
