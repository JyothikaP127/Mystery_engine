"""Drafts: access, creation, editing, structural problems, and preview."""

import copy

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from solver.examples import GARDEN_PARTY
from tests.conftest import make_settings
from tests.lab.conftest import create, lab_content

pytestmark = pytest.mark.integration


def test_lab_is_off_in_production_unless_enabled(db_url):
    off = create_app(make_settings(database_url=db_url, app_env="production", cors_origins="https://x.test"))
    with TestClient(off) as c:
        for method, path in (("post", "/api/lab/drafts"), ("post", "/api/lab/generate"),
                             ("post", "/api/lab/drafts/lookup")):
            assert getattr(c, method)(path, json={}).status_code == 404
        assert c.get("/api/arena/puzzles").status_code == 200
    on = create_app(make_settings(database_url=db_url, app_env="production", cors_origins="https://x.test",
                                  lab_enabled=True))
    with TestClient(on) as c:
        # On, but for signed-in accounts only (tests/accounts/test_lab_public.py covers the signed-in side).
        r = c.post("/api/lab/drafts", json={})
        assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"


def test_create_from_template_and_open_with_the_edit_key(client):
    r = client.post("/api/lab/drafts", json={})
    assert r.status_code == 201
    body = r.json()
    draft, token = body["draft"], body["token"]
    assert len(token) >= 40 and draft["revision"] == 1 and draft["origin"] == "blank"
    assert [c["id"] for c in draft["content"]["categories"]] == ["person", "pet"]
    assert draft["validation"] is None
    opened = client.get(f"/api/lab/drafts/{draft['id']}", headers={"X-Lab-Token": token})
    assert opened.status_code == 200 and opened.json()["content"] == draft["content"]


def test_wrong_or_missing_key_looks_like_a_missing_draft(client):
    draft, _ = create(client)
    for headers in ({}, {"X-Lab-Token": "nope"}):
        r = client.get(f"/api/lab/drafts/{draft['id']}", headers=headers)
        assert r.status_code == 404 and r.json()["error"]["code"] == "draft_not_found"
    assert client.get("/api/lab/drafts/00000000-0000-0000-0000-000000000000",
                      headers={"X-Lab-Token": "x"}).status_code == 404
    assert client.get("/api/lab/drafts/not-a-uuid", headers={"X-Lab-Token": "x"}).status_code == 422


def test_lookup_returns_only_drafts_with_valid_keys(client):
    a, ha = create(client)
    b, _ = create(client)
    r = client.post("/api/lab/drafts/lookup", json={"drafts": [
        {"id": a["id"], "token": ha["X-Lab-Token"]}, {"id": b["id"], "token": "wrong"}]})
    items = r.json()["items"]
    assert [i["id"] for i in items] == [a["id"]]
    assert items[0]["status"] == "VALIDATION_NEEDED"


@pytest.mark.parametrize(
    "mutate, path_fragment",
    [
        (lambda c: c["clues"].append({"id": "x", "text": "t", "constraints": [{"id": "k", "type": "xor", "a": "a", "b": "b"}]}),
         "clues"),
        (lambda c: c.update(solved=True), "solved"),
        (lambda c: c.update(slug="Not A Slug"), "slug"),
        (lambda c: c.update(categories=c["categories"] * 3), "categories"),
        (lambda c: c["clues"].append({"id": "x", "text": "t", "constraints": [
            {"id": "k", "type": "same", "a": "a", "b": "b", "code": "__import__('os')"}]}), "clues"),
    ],
    ids=["unsupported-type", "unknown-field", "bad-slug", "too-many-categories", "extra-constraint-field"],
)
def test_structurally_malformed_content_is_rejected(client, mutate, path_fragment):
    content = lab_content(GARDEN_PARTY, slug="malformed")
    mutate(content)
    r = client.post("/api/lab/drafts", json={"content": content})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert any(path_fragment in ".".join(map(str, d["loc"])) for d in r.json()["error"]["details"])


def test_saving_bumps_revision_and_rejects_stale_edits(client):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="edit-me"))
    content = copy.deepcopy(draft["content"])
    content["title"] = "Renamed"
    r = client.put(f"/api/lab/drafts/{draft['id']}", headers=h, json={"revision": 1, "content": content})
    assert r.status_code == 200 and r.json()["revision"] == 2 and r.json()["content"]["title"] == "Renamed"
    stale = client.put(f"/api/lab/drafts/{draft['id']}", headers=h, json={"revision": 1, "content": content})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "stale_revision"
    assert stale.json()["error"]["details"] == {"current_revision": 2}


def test_editing_after_validation_requires_revalidation(client):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="revalidate"))
    client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=h)
    lookup = lambda: client.post("/api/lab/drafts/lookup", json={"drafts": [{"id": draft["id"], "token": h["X-Lab-Token"]}]}).json()["items"][0]  # noqa: E731
    assert lookup()["status"] == "UNIQUE"
    client.put(f"/api/lab/drafts/{draft['id']}", headers=h, json={"revision": 1, "content": draft["content"]})
    assert lookup()["status"] == "VALIDATION_NEEDED"


def test_structural_edit_that_breaks_clues_is_reported_not_rewritten(client):
    content = lab_content(GARDEN_PARTY, slug="broken-refs")
    # Remove the entity "cat" (referenced by clues c1 and c3) and add a replacement.
    pets = content["categories"][1]["entities"]
    pets[:] = [e for e in pets if e["id"] != "cat"] + [{"id": "hamster", "name": "Hamster"}]
    draft, h = create(client, content)
    saved = client.get(f"/api/lab/drafts/{draft['id']}", headers=h).json()["content"]
    assert saved["clues"] == content["clues"]  # clues kept exactly as written

    report = client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=h).json()
    assert report["definition_valid"] is False and report["solver"] is None
    broken = {(i["clue_id"], i["code"]) for i in report["issues"]}
    assert ("clue-c1", "unknown_entity") in broken and ("clue-c3", "unknown_entity") in broken
    assert all(i["path"].startswith("clues[") for i in report["issues"])
    assert report["eligible_to_publish"] is False

    pr = client.get(f"/api/lab/drafts/{draft['id']}/preview", headers=h)
    assert pr.status_code == 422 and pr.json()["error"]["code"] == "draft_invalid"


def test_unequal_category_sizes_are_reported(client):
    content = lab_content(GARDEN_PARTY, slug="uneven")
    content["categories"][2]["entities"].append({"id": "milk", "name": "Milk"})
    draft, h = create(client, content)
    report = client.post(f"/api/lab/drafts/{draft['id']}/validate", headers=h).json()
    assert ("categories", "unequal_sizes") in {(i["path"], i["code"]) for i in report["issues"]}


def test_preview_uses_the_public_arena_model(client):
    draft, h = create(client, lab_content(GARDEN_PARTY, slug="preview-me"))
    body = client.get(f"/api/lab/drafts/{draft['id']}/preview", headers=h).json()
    assert set(body) == {"slug", "title", "summary", "instructions", "difficulty", "puzzle_type", "version",
                         "verified", "grid", "clues"}
    assert body["grid"]["anchor"] == "person" and len(body["clues"]) == 4
    assert "solution" not in str(body) and "constraint" not in str(body)


def test_deleting_a_draft(client):
    draft, h = create(client)
    assert client.delete(f"/api/lab/drafts/{draft['id']}", headers=h).status_code == 204
    assert client.get(f"/api/lab/drafts/{draft['id']}", headers=h).status_code == 404
