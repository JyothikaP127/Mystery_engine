"""Mystery Lab: account ownership, legacy edit keys, and claiming."""

import threading

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.lab import LabDraft
from tests.accounts.conftest import RELAXED, register
from tests.conftest import make_settings
from tests.lab.conftest import lab_content
from solver.examples import GARDEN_PARTY

pytestmark = pytest.mark.integration


def _row(engine, draft_id) -> LabDraft:
    with Session(engine) as s:
        return s.scalars(select(LabDraft).where(LabDraft.id == draft_id)).one()


def owned_draft(acct, content=None):
    r = acct.client.post("/api/lab/drafts", json={"content": content} if content else {}, headers=acct.h)
    assert r.status_code == 201, r.text
    return r.json()


def keyed_draft(client):
    r = client.post("/api/lab/drafts", json={})
    assert r.status_code == 201
    body = r.json()
    assert body["token"] and body["draft"]["access"] == "edit_key"
    return body["draft"]["id"], {"X-Lab-Token": body["token"]}


def test_signed_in_drafts_belong_to_the_account_and_have_no_key(browser, engine):
    acct = register(browser())
    body = owned_draft(acct)
    assert body["token"] is None and body["draft"]["access"] == "account"
    row = _row(engine, body["draft"]["id"])
    assert row.owner_id == acct.user["id"] and row.token_hash is None
    listed = acct.client.get("/api/lab/drafts").json()["items"]
    assert [d["id"] for d in listed] == [body["draft"]["id"]] and listed[0]["access"] == "account"


def test_owned_drafts_are_invisible_to_everyone_else(browser):
    alice = register(browser())
    bob = register(browser())
    draft_id = owned_draft(alice)["draft"]["id"]
    path = f"/api/lab/drafts/{draft_id}"
    anon = browser()
    for client, headers in ((anon, {}), (bob.client, bob.h), (anon, {"X-Lab-Token": "guess"})):
        assert client.get(path, headers=headers).status_code == 404
        assert client.get(f"{path}/preview", headers=headers).status_code == 404
        assert client.post(f"{path}/validate", headers=headers).status_code == 404
        assert client.put(path, json={"revision": 1, "content": lab_content(GARDEN_PARTY, slug="stolen")},
                          headers=headers).status_code == 404
        assert client.post(f"{path}/publish", json={"revision": 1}, headers=headers).status_code == 404
        assert client.delete(path, headers=headers).status_code == 404
        assert client.post(f"{path}/claim", headers=headers).status_code in (401, 404)
    assert bob.client.get("/api/lab/drafts").json()["items"] == []
    assert anon.get("/api/lab/drafts").status_code == 401
    # Not found and not yours are indistinguishable.
    unknown = bob.client.get("/api/lab/drafts/00000000-0000-4000-8000-000000000000").json()
    assert bob.client.get(path).json() == unknown
    assert alice.client.get(path).status_code == 200


def test_owner_edits_validates_previews_and_publishes_through_the_session(browser, engine):
    acct = register(browser())
    content = lab_content(GARDEN_PARTY, slug="owned-garden")
    draft = owned_draft(acct, content)["draft"]
    path = f"/api/lab/drafts/{draft['id']}"
    assert acct.client.put(path, json={"revision": 1, "content": content}).status_code == 403  # CSRF required
    saved = acct.client.put(path, json={"revision": 1, "content": content}, headers=acct.h)
    assert saved.status_code == 200 and saved.json()["revision"] == 2
    report = acct.client.post(f"{path}/validate", headers=acct.h).json()
    assert report["solver"]["status"] == "UNIQUE" and report["eligible_to_publish"]
    assert acct.client.get(f"{path}/preview").status_code == 200
    pub = acct.client.post(f"{path}/publish", json={"revision": 2}, headers=acct.h)
    assert pub.status_code == 200 and pub.json()["outcome"] == "created"
    public = browser().get("/api/arena/puzzles/owned-garden")
    assert public.status_code == 200 and acct.user["id"] not in public.text
    assert '"owner_id"' not in public.text and '"access"' not in public.text  # no ownership fields leak
    assert acct.client.delete(path, headers=acct.h).status_code == 204
    assert browser().get("/api/arena/puzzles/owned-garden").status_code == 200  # published stays published


def test_generate_and_edit_published_create_owned_drafts_when_signed_in(browser):
    acct = register(browser())
    gen = acct.client.post("/api/lab/generate", json={"size": 3, "categories": 2, "seed": 4}, headers=acct.h)
    assert gen.status_code == 201 and gen.json()["token"] is None and gen.json()["draft"]["access"] == "account"
    copy = acct.client.post("/api/lab/drafts/from-puzzle/garden-party", headers=acct.h)
    assert copy.status_code == 201 and copy.json()["token"] is None
    assert len(acct.client.get("/api/lab/drafts").json()["items"]) == 2
    assert acct.client.post("/api/lab/generate", json={"size": 3, "categories": 2}).status_code == 403


def test_anonymous_edit_key_drafts_still_work(browser):
    anon = browser()
    draft_id, key = keyed_draft(anon)
    assert anon.get(f"/api/lab/drafts/{draft_id}", headers=key).status_code == 200
    assert anon.post("/api/lab/drafts/lookup", json={"drafts": [{"id": draft_id, "token": key["X-Lab-Token"]}]}
                     ).json()["items"][0]["access"] == "edit_key"
    # A signed-in author holding the key can also open it (legacy access).
    acct = register(browser())
    assert acct.client.get(f"/api/lab/drafts/{draft_id}", headers=key).status_code == 200
    assert acct.client.get(f"/api/lab/drafts/{draft_id}").status_code == 404  # no key, not owned


def test_claiming_moves_a_keyed_draft_into_the_account_and_retires_the_key(browser, engine):
    anon = browser()
    draft_id, key = keyed_draft(anon)
    acct = register(browser())
    path = f"/api/lab/drafts/{draft_id}"
    assert acct.client.post(f"{path}/claim", headers=key).status_code == 403  # CSRF needed
    assert anon.post(f"{path}/claim", headers=key).status_code == 401          # must be signed in
    wrong = acct.client.post(f"{path}/claim", headers={**acct.h, "X-Lab-Token": "wrong-key"})
    assert wrong.status_code == 404
    assert _row(engine, draft_id).owner_id is None  # a failed claim changes nothing

    r = acct.client.post(f"{path}/claim", headers={**acct.h, **key})
    assert r.status_code == 200 and r.json()["access"] == "account" and r.json()["id"] == draft_id
    row = _row(engine, draft_id)
    assert row.owner_id == acct.user["id"] and row.token_hash is None and row.claimed_at is not None
    assert key["X-Lab-Token"] not in r.text

    assert acct.client.get(path).status_code == 200                      # now reachable through the account
    assert anon.get(path, headers=key).status_code == 404                # the old key opens nothing
    assert anon.put(path, json={"revision": 1, "content": lab_content(GARDEN_PARTY, slug="x")},
                    headers=key).status_code == 404
    assert anon.post("/api/lab/drafts/lookup",
                     json={"drafts": [{"id": draft_id, "token": key["X-Lab-Token"]}]}).json()["items"] == []
    other = register(browser())
    assert other.client.get(path, headers=key).status_code == 404
    assert other.client.post(f"{path}/claim", headers={**other.h, **key}).status_code == 404  # no takeover
    assert acct.client.post(f"{path}/claim", headers={**acct.h, **key}).status_code == 404     # not twice
    assert _row(engine, draft_id).owner_id == acct.user["id"]


def test_two_simultaneous_claims_have_exactly_one_winner(browser, engine):
    draft_id, key = keyed_draft(browser())
    claimants = [register(browser()) for _ in range(4)]
    barrier = threading.Barrier(len(claimants))
    codes = {}

    def run(acct):
        barrier.wait()
        codes[acct.user["id"]] = acct.client.post(f"/api/lab/drafts/{draft_id}/claim",
                                                  headers={**acct.h, **key}).status_code

    threads = [threading.Thread(target=run, args=(a,)) for a in claimants]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    winners = [uid for uid, code in codes.items() if code == 200]
    assert len(winners) == 1 and sorted(codes.values()) == [200, 404, 404, 404]
    assert _row(engine, draft_id).owner_id == winners[0]


def test_lab_stays_off_in_production_even_when_signed_in(seeded, db_url):
    app = create_app(make_settings(database_url=db_url, app_env="production", cors_origins="https://testserver",
                                   session_cookie_secure=True, **RELAXED))
    with TestClient(app, base_url="https://testserver") as c:
        acct = register(c)
        assert c.get("/api/lab/drafts").status_code == 404
        assert c.post("/api/lab/drafts", json={}, headers=acct.h).status_code == 404
        assert "Secure" in c.post("/api/auth/login", json={"email": acct.email, "password": acct.password}
                                  ).headers["set-cookie"]
