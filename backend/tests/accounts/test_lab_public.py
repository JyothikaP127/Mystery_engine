"""Mystery Lab in production with LAB_ENABLED=true (signed-in authors only).

Every Lab endpoint needs a signed-in session; edit keys only let an account
claim a legacy keyed draft; only the account that published a puzzle can
copy it into a draft or publish a new version of it; quotas and the solver
slot cap limit abuse. Development and test keep the trusted rules (the other
Lab tests).
"""

import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.lab import LabDraft
from app.models.puzzle import Puzzle
from app.schemas.lab import LabDraftContent
from app.services import lab, lab_limits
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


def _legacy_keyed_draft(engine, slug):
    """A keyed draft as Phase 5 (or a development server) left it: no owner, an edit key."""
    with Session(engine) as s:
        draft, token = lab.create_draft(s, LabDraftContent.model_validate(lab_content(GARDEN_PARTY, slug=slug)))
        return draft.id, token


def _live_version(engine, slug):
    with Session(engine) as s:
        return s.scalar(select(Puzzle.published_version).where(Puzzle.slug == slug))


def _draft_count(engine):
    with Session(engine) as s:
        return s.scalar(select(func.count()).select_from(LabDraft))


# ------------------------------------------------------- signed-in only


def test_health_reports_the_lab_on_for_accounts_only(browser):
    assert browser().get("/api/health").json()["features"] == {"lab": True, "lab_requires_account": True}


def test_anonymous_visitors_get_401_from_every_lab_endpoint(browser, engine):
    owner = register(browser())
    owned = _create(owner.client, owner.h).json()["draft"]
    legacy_id, key = _legacy_keyed_draft(engine, "anon-legacy")
    before = _draft_count(engine)
    anon = browser()
    tried: set[tuple[str, str]] = set()
    for draft_id, headers in ((owned["id"], {}), (legacy_id, {"X-Lab-Token": key})):
        path = f"/api/lab/drafts/{draft_id}"
        for method, url, body in (
            ("get", "/api/lab/drafts", None), ("post", "/api/lab/drafts", {}),
            ("post", "/api/lab/generate", {"seed": 1}), ("get", "/api/lab/editable-puzzles", None),
            ("post", "/api/lab/drafts/lookup", {"drafts": [{"id": legacy_id, "token": key}]}),
            ("post", "/api/lab/drafts/from-puzzle/garden-party", None),
            ("get", path, None), ("put", path, {"revision": 1, "content": owned["content"]}),
            ("delete", path, None), ("post", f"{path}/validate", None), ("get", f"{path}/preview", None),
            ("post", f"{path}/publish", {"revision": 1}), ("post", f"{path}/claim", None),
            ("post", "/api/lab/published/garden-party/unpublish", None),
        ):
            tried.add((method.upper(), url.replace(draft_id, "{draft_id}").replace("garden-party", "{slug}")))
            r = anon.request(method, url, json=body, headers=headers)
            assert r.status_code == 401, (method, url, r.status_code)
            assert r.json()["error"]["code"] == "not_authenticated"
            assert "content" not in r.text and "token" not in r.json()
    assert _draft_count(engine) == before  # nothing was created or deleted
    # Every Lab operation the API offers was tried, so a new endpoint cannot be missed.
    offered = {(m.upper(), p) for p, ops in anon.app.openapi()["paths"].items() if p.startswith("/api/lab")
               for m in ops}
    assert tried == offered, offered ^ tried
    assert owner.client.get(f"/api/lab/drafts/{owned['id']}").status_code == 200


def test_edit_keys_only_let_an_account_claim_a_legacy_draft(browser, engine):
    draft_id, token = _legacy_keyed_draft(engine, "legacy-claimed")
    key = {"X-Lab-Token": token}
    path = f"/api/lab/drafts/{draft_id}"
    alice = register(browser())
    # Signed in with the key: it opens nothing (the key is ignored in production).
    assert alice.client.get(path, headers=key).status_code == 404
    assert alice.client.post(f"{path}/validate", headers={**alice.h, **key}).status_code == 404
    assert alice.client.post(f"{path}/publish", json={"revision": 1}, headers={**alice.h, **key}).status_code == 404
    # The key holder can see that the draft exists and claim it.
    held = alice.client.post("/api/lab/drafts/lookup", json={"drafts": [{"id": draft_id, "token": token}]},
                             headers=alice.h).json()["items"]
    assert [d["id"] for d in held] == [draft_id]
    assert alice.client.post(f"{path}/claim", headers={**alice.h, **key}).status_code == 200
    draft = alice.client.get(path).json()
    assert draft["access"] == "account"
    assert _publish(alice.client, draft, alice.h).status_code == 200
    # Afterwards the copied key is useless to everyone else.
    bob = register(browser())
    assert bob.client.post(f"{path}/claim", headers={**bob.h, **key}).status_code == 404
    assert bob.client.get(path, headers=key).status_code == 404


def test_claiming_still_needs_the_csrf_token(browser, engine):
    draft_id, token = _legacy_keyed_draft(engine, "legacy-csrf")
    acct = register(browser())
    r = acct.client.post(f"/api/lab/drafts/{draft_id}/claim", headers={"X-Lab-Token": token})
    assert r.status_code == 403
    with Session(engine) as s:
        assert s.scalar(select(LabDraft.owner_id).where(LabDraft.id == draft_id)) is None


# ------------------------------------------------------------- publishing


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
    alice, bob = register(browser()), register(browser())
    _published_by(alice, "alice-original")

    # Bob cannot copy it (no formal clues, no solution) or overwrite it.
    assert bob.client.post("/api/lab/drafts/from-puzzle/alice-original", headers=bob.h).status_code == 404
    stolen = _create(bob.client, bob.h, lab_content(GARDEN_PARTY, slug="alice-original")).json()["draft"]
    assert _publish(bob.client, stolen, bob.h).status_code == 422
    assert _live_version(engine, "alice-original") == 1

    # The editable list shows each account only its own puzzles.
    assert [p["slug"] for p in alice.client.get("/api/lab/editable-puzzles").json()["items"]] == ["alice-original"]
    assert bob.client.get("/api/lab/editable-puzzles").json()["items"] == []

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


def test_only_proven_unique_drafts_are_published(browser, engine):
    acct = register(browser())
    for content, slug in ((None, None), (lab_content({**GARDEN_PARTY, "constraints": GARDEN_PARTY["constraints"][:1]},
                                                     slug="ambiguous-public"), "ambiguous-public")):
        draft = _create(acct.client, acct.h, content).json()["draft"]
        r = _publish(acct.client, draft, acct.h)
        assert r.status_code == 422 and r.json()["error"]["code"] == "publish_refused"
        if slug:
            assert _live_version(engine, slug) is None  # nothing partial was left behind


def test_validation_reports_and_solutions_stay_with_the_author(browser):
    alice, bob = register(browser()), register(browser())
    draft = _create(alice.client, alice.h, lab_content(GARDEN_PARTY, slug="private-solution")).json()["draft"]
    report = alice.client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=alice.h).json()
    assert report["solver"]["solution"]  # the author sees it
    path = f"/api/lab/drafts/{draft['id']}"
    assert bob.client.post(f"{path}/validate", headers=bob.h).status_code == 404
    assert bob.client.get(path).status_code == 404
    assert bob.client.put(path, json={"revision": 1, "content": draft["content"]}, headers=bob.h).status_code == 404
    assert bob.client.post(f"{path}/publish", json={"revision": 1}, headers=bob.h).status_code == 404
    assert bob.client.post(f"{path}/claim", headers=bob.h).status_code == 404
    assert bob.client.get(f"{path}/preview").status_code == 404
    assert bob.client.delete(path, headers=bob.h).status_code == 404
    assert alice.client.get(path).status_code == 200  # still Alice's, untouched
    _publish(alice.client, draft, alice.h)
    public = browser().get("/api/arena/puzzles/private-solution")
    assert public.status_code == 200
    assert "solution" not in public.json() and "constraints" not in public.text and draft["id"] not in public.text


# ----------------------------------------------------------------- quotas


def test_draft_creation_is_limited_per_account(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(2, lab_limits.HOUR))
    acct = register(browser())
    assert [_create(acct.client, acct.h).status_code for _ in range(2)] == [201, 201]
    r = _create(acct.client, acct.h)
    assert r.status_code == 429 and r.json()["error"]["code"] == "lab_limit_reached"
    assert int(r.headers["Retry-After"]) > 0
    other = register(browser())
    assert _create(other.client, other.h).status_code == 201  # per account, not global


def test_many_accounts_cannot_exceed_the_site_wide_quotas(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(100, lab_limits.HOUR, total=2))
    monkeypatch.setitem(lab_limits.QUOTAS, "generate", lab_limits.Quota(100, lab_limits.HOUR, total=1))
    accounts = [register(browser()) for _ in range(3)]
    assert [_create(a.client, a.h).status_code for a in accounts] == [201, 201, 429]
    r = _create(accounts[2].client, accounts[2].h)
    assert r.status_code == 429 and "for everyone" in r.json()["error"]["message"]
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(100, lab_limits.HOUR))
    body = {"size": 3, "categories": 2, "seed": 4}
    assert accounts[0].client.post("/api/lab/generate", json=body, headers=accounts[0].h).status_code == 201
    assert accounts[1].client.post("/api/lab/generate", json=body, headers=accounts[1].h).status_code == 429


def test_the_shipped_quotas_have_site_wide_caps():
    for action, quota in lab_limits.QUOTAS.items():
        assert quota.total is not None and quota.total >= quota.per_account, action


def test_parallel_requests_cannot_exceed_a_quota(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "create", lab_limits.Quota(3, lab_limits.HOUR))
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
    monkeypatch.setitem(lab_limits.QUOTAS, "generate", lab_limits.Quota(1, lab_limits.HOUR))
    acct = register(browser())
    body = {"size": 3, "categories": 2, "seed": 4}
    assert acct.client.post("/api/lab/generate", json=body, headers=acct.h).status_code == 201
    assert acct.client.post("/api/lab/generate", json=body, headers=acct.h).status_code == 429


def test_validation_is_limited(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "solve", lab_limits.Quota(2, lab_limits.HOUR))
    acct = register(browser())
    draft = _create(acct.client, acct.h).json()["draft"]
    path = f"/api/lab/drafts/{draft['id']}/validate"
    assert [acct.client.post(path, headers=acct.h).status_code for _ in range(3)] == [200, 200, 429]


def test_only_successful_publications_count_toward_the_daily_limit(browser, monkeypatch):
    monkeypatch.setitem(lab_limits.QUOTAS, "publish", lab_limits.Quota(1, lab_limits.HOUR))
    acct = register(browser())
    blank = _create(acct.client, acct.h).json()["draft"]
    assert _publish(acct.client, blank, acct.h).status_code == 422  # refused: not counted
    _published_by(acct, "daily-limit-one")
    second = _create(acct.client, acct.h, lab_content(GARDEN_PARTY, slug="daily-limit-two")).json()["draft"]
    r = _publish(acct.client, second, acct.h)
    assert r.status_code == 429 and r.json()["error"]["code"] == "lab_limit_reached"
    assert browser().get("/api/arena/puzzles/daily-limit-two").status_code == 404


def test_an_account_can_keep_only_so_many_drafts(browser, engine, monkeypatch):
    monkeypatch.setattr(lab_limits, "MAX_DRAFTS_PER_ACCOUNT", 2)
    keyed_id, token = _legacy_keyed_draft(engine, "legacy-over-cap")
    acct = register(browser())
    assert [_create(acct.client, acct.h).status_code for _ in range(2)] == [201, 201]
    r = _create(acct.client, acct.h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "draft_limit_reached"
    assert acct.client.post("/api/lab/generate", json={"seed": 1}, headers=acct.h).status_code == 422
    claim = acct.client.post(f"/api/lab/drafts/{keyed_id}/claim", headers={**acct.h, "X-Lab-Token": token})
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


def test_public_game_endpoints_stay_read_only(browser):
    anon = browser()
    for method, url in (("post", "/api/arena/puzzles"), ("put", "/api/arena/puzzles/garden-party"),
                        ("delete", "/api/arena/puzzles/garden-party"), ("post", "/api/cases"),
                        ("delete", "/api/cases/wexcombe-sapphire")):
        assert anon.request(method, url, json={}).status_code in (404, 405), (method, url)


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
