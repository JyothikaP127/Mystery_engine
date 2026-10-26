"""Mystery Lab in production with LAB_ENABLED=true (public use).

Publishing needs an account; only the account that published a puzzle can
copy it into a draft or publish a new version of it; quotas and the solver
slot cap limit abuse. Development and test keep the trusted rules (the other
Lab tests).
"""

import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.puzzle import Puzzle
from app.services import lab_limits
from tests.accounts.conftest import RELAXED, register
from tests.conftest import make_settings
from tests.lab.conftest import lab_content
from solver.examples import GARDEN_PARTY

pytestmark = pytest.mark.integration

ORIGIN = "https://testserver"


@pytest.fixture(scope="module")
def public_app(seeded, db_url):
    return create_app(make_settings(database_url=db_url, app_env="production", cors_origins=ORIGIN,
                                    lab_enabled=True, **RELAXED))


@pytest.fixture
def browser(public_app, engine):
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE auth_rate_limits"))  # disposable test database
    opened = []

    def make() -> TestClient:
        c = TestClient(public_app, base_url=ORIGIN)  # https, so the Secure session cookie is sent
        c.__enter__()
        opened.append(c)
        return c

    yield make
    for c in opened:
        c.__exit__(None, None, None)


def _create(client, headers=None, content=None):
    return client.post("/api/lab/drafts", json={"content": content} if content else {}, headers=headers or {})


def _publish(client, draft, headers):
    return client.post(f"/api/lab/drafts/{draft['id']}/publish", json={"revision": draft["revision"]},
                       headers=headers)


def _published_by(acct, slug):
    r = _create(acct.client, acct.h, lab_content(GARDEN_PARTY, slug=slug))
    assert r.status_code == 201, r.text
    draft = r.json()["draft"]
    r = _publish(acct.client, draft, acct.h)
    assert r.status_code == 200 and r.json()["outcome"] == "created", r.text
    return draft


def _live_version(engine, slug):
    with Session(engine) as s:
        return s.scalar(select(Puzzle.published_version).where(Puzzle.slug == slug))


# ------------------------------------------------------------- publishing


def test_health_reports_the_lab_on(browser):
    assert browser().get("/api/health").json()["features"] == {"lab": True}


def test_anonymous_visitors_cannot_publish_but_can_claim_then_publish(browser):
    anon = browser()
    r = _create(anon, content=lab_content(GARDEN_PARTY, slug="anon-then-claimed"))
    assert r.status_code == 201
    draft, key = r.json()["draft"], {"X-Lab-Token": r.json()["token"]}
    assert anon.post(f"/api/lab/drafts/{draft['id']}/validate", headers=key).status_code == 200
    refused = _publish(anon, draft, key)
    assert refused.status_code == 401 and refused.json()["error"]["code"] == "not_authenticated"
    assert anon.get("/api/arena/puzzles/anon-then-claimed").status_code == 404  # nothing was published

    acct = register(anon)
    claimed = anon.post(f"/api/lab/drafts/{draft['id']}/claim", headers={**acct.h, **key})
    assert claimed.status_code == 200
    assert _publish(anon, claimed.json(), acct.h).status_code == 200
    assert anon.get("/api/arena/puzzles/anon-then-claimed").status_code == 200


def test_nobody_can_publish_over_a_built_in_puzzle(browser, engine):
    acct = register(browser())
    before = _live_version(engine, "garden-party")
    # Copying it into a draft is refused like an unknown puzzle (it would expose the formal clues).
    copy = acct.client.post("/api/lab/drafts/from-puzzle/garden-party", headers=acct.h)
    assert copy.status_code == 404 and copy.json()["error"]["code"] == "puzzle_not_found"
    # A hand-made draft with the same slug cannot replace it either.
    draft = _create(acct.client, acct.h, lab_content(GARDEN_PARTY, slug="garden-party")).json()["draft"]
    report = acct.client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=acct.h).json()
    assert not report["eligible_to_publish"]
    assert any("did not publish" in b for b in report["publish_blockers"])
    refused = _publish(acct.client, draft, acct.h)
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "publish_refused"
    assert _live_version(engine, "garden-party") == before


def test_only_the_publishing_account_can_copy_or_update_its_puzzle(browser, engine):
    alice, bob, anon = register(browser()), register(browser()), browser()
    _published_by(alice, "alice-original")

    # Bob and anonymous visitors cannot copy it (no formal clues, no solution) or overwrite it.
    for client, headers in ((bob.client, bob.h), (anon, {})):
        r = client.post("/api/lab/drafts/from-puzzle/alice-original", headers=headers)
        assert r.status_code == 404
    stolen = _create(bob.client, bob.h, lab_content(GARDEN_PARTY, slug="alice-original")).json()["draft"]
    assert _publish(bob.client, stolen, bob.h).status_code == 422
    assert _live_version(engine, "alice-original") == 1

    # The editable list shows each account only its own puzzles.
    assert [p["slug"] for p in alice.client.get("/api/lab/editable-puzzles").json()["items"]] == ["alice-original"]
    assert bob.client.get("/api/lab/editable-puzzles").json()["items"] == []
    assert anon.get("/api/lab/editable-puzzles").json()["items"] == []

    # Alice can open her puzzle again and publish a new version.
    copy = alice.client.post("/api/lab/drafts/from-puzzle/alice-original", headers=alice.h)
    assert copy.status_code == 201
    draft = copy.json()["draft"]
    content = draft["content"]
    content["clues"][0]["text"] = "Reworded first clue."
    saved = alice.client.put(f"/api/lab/drafts/{draft['id']}", json={"revision": 1, "content": content},
                             headers=alice.h).json()
    r = _publish(alice.client, saved, alice.h)
    assert r.status_code == 200 and r.json()["outcome"] == "new_version"
    assert _live_version(engine, "alice-original") == 2


def test_validation_reports_and_solutions_stay_with_the_author(browser):
    alice, bob = register(browser()), register(browser())
    draft = _create(alice.client, alice.h, lab_content(GARDEN_PARTY, slug="private-solution")).json()["draft"]
    report = alice.client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=alice.h).json()
    assert report["solver"]["solution"]  # the author sees it
    path = f"/api/lab/drafts/{draft['id']}"
    assert bob.client.post(f"{path}/validate", headers=bob.h).status_code == 404
    assert bob.client.get(path).status_code == 404
    _publish(alice.client, draft, alice.h)
    public = browser().get("/api/arena/puzzles/private-solution")
    assert public.status_code == 200 and "solution" not in public.json()


# ----------------------------------------------------------------- quotas


def test_draft_creation_is_limited_per_account(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(2, 2, 100, lab_limits.HOUR))
    acct = register(browser())
    assert [_create(acct.client, acct.h).status_code for _ in range(2)] == [201, 201]
    r = _create(acct.client, acct.h)
    assert r.status_code == 429 and r.json()["error"]["code"] == "lab_limit_reached"
    assert int(r.headers["Retry-After"]) > 0
    other = register(browser())
    assert _create(other.client, other.h).status_code == 201  # per account, not global


def test_anonymous_creation_is_limited_per_client_and_overall(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(100, 2, 3, lab_limits.HOUR))
    anon = browser()
    assert [_create(anon).status_code for _ in range(3)] == [201, 201, 429]
    with TestClient(anon.app, base_url=ORIGIN, client=("203.0.113.9", 50000)) as elsewhere:
        assert _create(elsewhere).status_code == 201  # another address has its own bucket...
        assert _create(elsewhere).status_code == 429  # ...but all anonymous visitors share a total


def test_parallel_requests_cannot_exceed_a_quota(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(3, 3, 100, lab_limits.HOUR))
    acct = register(browser())
    devices = [acct.sign_in_again(browser()) for _ in range(8)]
    barrier, codes = threading.Barrier(len(devices)), []

    def run(device):
        barrier.wait()
        codes.append(_create(device.client, device.h).status_code)

    threads = [threading.Thread(target=run, args=(d,)) for d in devices]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [201] * 3 + [429] * 5, codes


def test_generation_is_limited(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "generate", lab_limits.Quota(1, 1, 10, lab_limits.HOUR))
    acct = register(browser())
    body = {"size": 3, "categories": 2, "seed": 4}
    assert acct.client.post("/api/lab/generate", json=body, headers=acct.h).status_code == 201
    assert acct.client.post("/api/lab/generate", json=body, headers=acct.h).status_code == 429


def test_validation_is_limited(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "solve", lab_limits.Quota(2, 2, 10, lab_limits.HOUR))
    acct = register(browser())
    draft = _create(acct.client, acct.h).json()["draft"]
    path = f"/api/lab/drafts/{draft['id']}/validate"
    assert [acct.client.post(path, headers=acct.h).status_code for _ in range(3)] == [200, 200, 429]


def test_only_successful_publications_count_toward_the_daily_limit(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "publish", lab_limits.Quota(1, 0, 0, lab_limits.HOUR))
    acct = register(browser())
    blank = _create(acct.client, acct.h).json()["draft"]
    assert _publish(acct.client, blank, acct.h).status_code == 422  # refused: not counted
    _published_by(acct, "daily-limit-one")
    second = _create(acct.client, acct.h, lab_content(GARDEN_PARTY, slug="daily-limit-two")).json()["draft"]
    r = _publish(acct.client, second, acct.h)
    assert r.status_code == 429 and r.json()["error"]["code"] == "lab_limit_reached"
    assert browser().get("/api/arena/puzzles/daily-limit-two").status_code == 404


def test_an_account_can_keep_only_so_many_drafts(browser, monkeypatch):
    monkeypatch.setattr(lab_limits, "MAX_DRAFTS_PER_ACCOUNT", 2)
    anon = browser()
    keyed = _create(anon).json()
    acct = register(anon)
    assert [_create(acct.client, acct.h).status_code for _ in range(2)] == [201, 201]
    r = _create(acct.client, acct.h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "draft_limit_reached"
    assert acct.client.post("/api/lab/generate", json={"seed": 1}, headers=acct.h).status_code == 422
    claim = acct.client.post(f"/api/lab/drafts/{keyed['draft']['id']}/claim",
                             headers={**acct.h, "X-Lab-Token": keyed["token"]})
    assert claim.status_code == 422
    # Deleting a draft frees a place.
    first = acct.client.get("/api/lab/drafts").json()["items"][0]["id"]
    assert acct.client.delete(f"/api/lab/drafts/{first}", headers=acct.h).status_code == 204
    assert _create(acct.client, acct.h).status_code == 201


def test_csrf_and_origin_checks_still_guard_signed_in_lab_writes(browser):
    acct = register(browser())
    assert _create(acct.client).status_code == 403  # no CSRF token
    foreign = acct.client.post("/api/lab/drafts", json={}, headers={**acct.h, "Origin": "https://evil.example"})
    assert foreign.status_code == 403 and foreign.json()["error"]["code"] == "origin_not_allowed"
    assert acct.client.get("/api/lab/drafts").json()["items"] == []


# ------------------------------------------------------------ solver slots


def test_solver_work_is_refused_when_every_slot_is_busy(browser, monkeypatch):
    acct = register(browser())
    draft = _create(acct.client, acct.h, lab_content(GARDEN_PARTY, slug="busy-solver")).json()["draft"]
    monkeypatch.setattr(lab_limits, "_solver_slots", threading.BoundedSemaphore(1))
    lab_limits._solver_slots.acquire()  # another request is using the only slot
    try:
        for r in (acct.client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=acct.h),
                  _publish(acct.client, draft, acct.h),
                  acct.client.post("/api/lab/generate", json={"seed": 1}, headers=acct.h)):
            assert r.status_code == 503 and r.json()["error"]["code"] == "lab_busy"
            assert r.headers["Retry-After"] == "5"
        assert acct.client.get(f"/api/lab/drafts/{draft['id']}").status_code == 200  # no solver: unaffected
    finally:
        lab_limits._solver_slots.release()
    assert acct.client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=acct.h).status_code == 200
    assert browser().get("/api/arena/puzzles/busy-solver").status_code == 404  # the refused publish did nothing
