"""Saved progress: persistence, cross-device resume, conflicts, validation,
server-recorded completion, ownership, and privacy."""

import json
import threading

import pytest

from app.content.detective_cases import DETECTIVE_CASES
from tests.accounts.conftest import register, solution_of

pytestmark = pytest.mark.integration

SLUG = "garden-party"
CASE = "wexcombe-sapphire"
CASE_PUZZLE = {c.slug: c.puzzle_slug for c in DETECTIVE_CASES}


def arena_url(slug=SLUG):
    return f"/api/me/arena/{slug}/progress"


def case_url(slug=CASE):
    return f"/api/me/cases/{slug}/progress"


def puzzle(c, slug=SLUG):
    return c.get(f"/api/arena/puzzles/{slug}").json()


def case_detail(c, slug=CASE):
    return c.get(f"/api/cases/{slug}").json()


def some_cell(detail):
    rows = [e["id"] for cat in detail["grid"]["categories"] if cat["id"] == detail["grid"]["anchor"]
            for e in cat["entities"]]
    item = next(e["id"] for cat in detail["grid"]["categories"] if cat["id"] != detail["grid"]["anchor"]
                for e in cat["entities"])
    return f"{item}|{rows[0]}"


def save(acct, revision, state, version=1, url=None):
    return acct.client.put(url or arena_url(), json={"version": version, "revision": revision, "state": state},
                           headers=acct.h)


# ----------------------------------------------------------------- Arena


def test_nothing_saved_yet_is_revision_zero(browser):
    acct = register(browser())
    r = acct.client.get(arena_url(), params={"version": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["revision"] == 0 and body["state"] == {"marks": {}, "notes": ""}
    assert body["status"] == "in_progress" and body["completed"] is False and body["updated_at"] is None
    assert r.headers["cache-control"] == "no-store"


def test_save_and_resume_on_another_device(browser):
    laptop = register(browser())
    cell = some_cell(puzzle(laptop.client))
    state = {"marks": {cell: {"value": "no", "source": "player"}}, "notes": "Alice dislikes cats?"}
    r = save(laptop, 0, state)
    assert r.status_code == 200 and r.json()["revision"] == 1 and r.json()["state"] == state

    phone = laptop.sign_in_again(browser())  # a new session on a different device
    resumed = phone.client.get(arena_url(), params={"version": 1}).json()
    assert resumed["state"] == state and resumed["revision"] == 1
    assert resumed["version"] == 1 and resumed["slug"] == SLUG


def test_stale_revision_is_refused_instead_of_overwriting(browser):
    laptop = register(browser())
    phone = laptop.sign_in_again(browser())
    assert save(laptop, 0, {"notes": "from laptop"}).status_code == 200
    stale = save(phone, 0, {"notes": "from phone (stale)"})
    assert stale.status_code == 409
    err = stale.json()["error"]
    assert err["code"] == "stale_revision" and err["details"] == {"current_revision": 1}
    assert laptop.client.get(arena_url(), params={"version": 1}).json()["state"]["notes"] == "from laptop"
    # The phone reloads the revision and may then deliberately replace it.
    assert save(phone, 1, {"notes": "phone wins after reload"}).json()["revision"] == 2


def test_concurrent_saves_with_the_same_base_revision_let_exactly_one_win(browser):
    a = register(browser())
    devices = [a] + [a.sign_in_again(browser()) for _ in range(3)]
    barrier = threading.Barrier(len(devices))
    results = []

    def run(acct, i):
        barrier.wait()
        results.append(save(acct, 0, {"notes": f"device {i}"}).status_code)

    threads = [threading.Thread(target=run, args=(d, i)) for i, d in enumerate(devices)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [200, 409, 409, 409]
    final = a.client.get(arena_url(), params={"version": 1}).json()
    assert final["revision"] == 1 and final["state"]["notes"].startswith("device ")


@pytest.mark.parametrize("state, code", [
    ({"marks": {"unicorn|alice": {"value": "yes", "source": "player"}}}, "invalid_progress"),
    ({"marks": {"cat|nobody": {"value": "yes", "source": "player"}}}, "invalid_progress"),
    ({"marks": {"alice|alice": {"value": "yes", "source": "player"}}}, "invalid_progress"),  # a row is not an item
    ({"marks": {"no-separator": {"value": "yes", "source": "player"}}}, "validation_error"),
    ({"marks": {"cat|alice": {"value": "maybe", "source": "player"}}}, "validation_error"),
    ({"marks": {"cat|alice": {"value": "yes", "source": "server"}}}, "validation_error"),
    ({"notes": "x" * 2001}, "validation_error"),
    ({"solved": True}, "validation_error"),  # completion cannot be claimed by the client
])
def test_invalid_progress_is_rejected_and_nothing_is_stored(browser, state, code):
    acct = register(browser())
    r = save(acct, 0, state)
    assert r.status_code == 422 and r.json()["error"]["code"] == code
    assert acct.client.get(arena_url(), params={"version": 1}).json()["revision"] == 0


@pytest.mark.parametrize("body", [
    {"version": 1, "revision": 0, "state": {}, "status": "solved"},
    {"version": 1, "revision": 0, "state": {}, "attempts": 0},
    {"version": 1, "revision": -1, "state": {}},
    {"version": 0, "revision": 0, "state": {}},
    {"version": 1, "state": {}},
])
def test_server_owned_fields_and_bad_envelopes_are_rejected(browser, body):
    acct = register(browser())
    assert acct.client.put(arena_url(), json=body, headers=acct.h).status_code == 422


def test_version_mismatch_and_unknown_puzzles(browser):
    acct = register(browser())
    r = acct.client.get(arena_url(), params={"version": 2})
    assert r.status_code == 409 and r.json()["error"]["code"] == "version_mismatch"
    assert save(acct, 0, {}, version=2).status_code == 409
    assert acct.client.get(arena_url("no-such-puzzle"), params={"version": 1}).status_code == 404
    # A case's formal puzzle is not an Arena puzzle.
    assert acct.client.get(arena_url(CASE_PUZZLE[CASE]), params={"version": 1}).status_code == 404
    assert acct.client.get(arena_url(), params={"version": "x"}).status_code == 422


def test_progress_needs_a_signed_in_session_and_csrf(browser):
    anon = browser()
    assert anon.get(arena_url(), params={"version": 1}).status_code == 401
    assert anon.put(arena_url(), json={"version": 1, "revision": 0, "state": {}}).status_code == 401
    acct = register(browser())
    assert acct.client.put(arena_url(), json={"version": 1, "revision": 0, "state": {}}).status_code == 403


def test_players_only_ever_see_their_own_progress(browser):
    alice = register(browser())
    bob = register(browser())
    assert save(alice, 0, {"notes": "alice's private notes"}).status_code == 200
    bobs = bob.client.get(arena_url(), params={"version": 1}).json()
    assert bobs["revision"] == 0 and bobs["state"]["notes"] == ""
    # Bob saving does not touch Alice's row (there is no way to name it).
    assert save(bob, 0, {"notes": "bob"}).status_code == 200
    assert alice.client.get(arena_url(), params={"version": 1}).json()["state"]["notes"] == "alice's private notes"
    assert "alice's private notes" not in json.dumps(bob.client.get("/api/me/progress").json())
    # Owner ids in the query string or body are ignored or refused, never trusted.
    r = bob.client.get(arena_url(), params={"version": 1, "user_id": alice.user["id"]})
    assert r.json()["state"]["notes"] == "bob"
    body = {"version": 1, "revision": 1, "state": {"notes": "x"}, "user_id": alice.user["id"]}
    assert bob.client.put(arena_url(), json=body, headers=bob.h).status_code == 422


def test_revoked_session_loses_access_immediately(browser):
    acct = register(browser())
    assert save(acct, 0, {"notes": "secret"}).status_code == 200
    acct.client.post("/api/auth/logout", headers=acct.h)
    assert acct.client.get(arena_url(), params={"version": 1}).status_code == 401
    assert acct.client.get("/api/me/progress").status_code == 401


def test_answer_checks_are_recorded_by_the_server(browser, seeded):
    acct = register(browser())
    solution = solution_of(seeded, SLUG)
    wrong = dict(solution)
    a, b = list(wrong)[:2]
    wrong[a], wrong[b] = wrong[b], wrong[a]

    r = acct.client.post(f"/api/arena/puzzles/{SLUG}/check", json={"version": 1, "assignment": wrong}, headers=acct.h)
    assert r.status_code == 200 and r.json()["correct"] is False
    p = acct.client.get(arena_url(), params={"version": 1}).json()
    assert p["attempts"] == 1 and p["status"] == "in_progress" and p["completed"] is False
    assert p["history"][0]["correct"] is False and p["history"][0]["count"] == r.json()["broken_clue_count"]

    r = acct.client.post(f"/api/arena/puzzles/{SLUG}/check", json={"version": 1, "assignment": solution},
                         headers=acct.h)
    assert r.json()["correct"] is True
    p = acct.client.get(arena_url(), params={"version": 1}).json()
    assert p["attempts"] == 2 and p["status"] == "solved" and p["completed"] is True and p["solved_at"]
    assert solution_of(seeded, SLUG) == solution  # nothing about the puzzle changed
    # The progress response holds no solution: the state is still the player's own (empty) marks.
    assert p["state"]["marks"] == {}


def test_checks_without_csrf_are_served_but_not_recorded(browser, seeded):
    acct = register(browser())
    r = acct.client.post(f"/api/arena/puzzles/{SLUG}/check",
                         json={"version": 1, "assignment": solution_of(seeded, SLUG)})
    assert r.status_code == 200 and r.json()["correct"] is True  # public behaviour unchanged
    p = acct.client.get(arena_url(), params={"version": 1}).json()
    assert p["attempts"] == 0 and p["completed"] is False


def test_hints_are_counted_and_restart_keeps_notes_and_completion(browser, seeded):
    acct = register(browser())
    h = acct.client.post(f"/api/arena/puzzles/{SLUG}/hint", json={"version": 1}, headers=acct.h)
    assert h.json()["status"] == "hint"
    cell = some_cell(puzzle(acct.client))
    assert save(acct, 0, {"marks": {cell: {"value": "no", "source": "hint"}}, "notes": "keep me"}).status_code == 200
    acct.client.post(f"/api/arena/puzzles/{SLUG}/check", json={"version": 1, "assignment": solution_of(seeded, SLUG)},
                     headers=acct.h)
    before = acct.client.get(arena_url(), params={"version": 1}).json()
    assert before["hints_used"] == 1 and before["completed"] is True

    stale = acct.client.post(f"{arena_url()}/restart", json={"version": 1, "revision": 0}, headers=acct.h)
    assert stale.status_code == 409
    r = acct.client.post(f"{arena_url()}/restart", json={"version": 1, "revision": before["revision"]}, headers=acct.h)
    after = r.json()
    assert after["state"] == {"marks": {}, "notes": "keep me"}
    assert after["status"] == "in_progress" and after["attempts"] == 0 and after["hints_used"] == 0
    assert after["completed"] is True and after["solved_at"] == before["solved_at"]  # completed once
    assert after["revision"] == before["revision"] + 1


# ------------------------------------------------------------------ cases


def test_case_progress_round_trip_across_devices(browser):
    detail = case_detail(browser())
    suspect = detail["suspects"][0]["id"]
    option = detail["questions"][0]["options"][0]["id"]
    evidence = detail["evidence"][0]["id"]
    event = detail["timeline"][0]["id"]
    state = {
        "notes": "The gardener lied about the time.",
        "draft": {option: suspect},
        "hypotheses": [
            {"id": "h1", "evidence_id": evidence, "target_type": "suspect", "target_id": suspect, "stance": "implicates"},
            {"id": "h2", "evidence_id": evidence, "target_type": "event", "target_id": event, "stance": "relates"},
        ],
        "facts": [{"kind": "elimination", "entity": option, "suspect": suspect, "explanation": "From the hint.",
                   "evidence_ids": [evidence]}],
    }
    desk = register(browser())
    r = save(desk, 0, state, url=case_url())
    assert r.status_code == 200 and r.json()["state"] == state
    assert r.json()["culprit_name"] is None and r.json()["epilogue"] is None
    other = desk.sign_in_again(browser())
    assert other.client.get(case_url(), params={"version": 1}).json()["state"] == state


@pytest.mark.parametrize("patch", [
    {"draft": {"nobody": "priya"}},
    {"draft": {"library": "nobody"}},
    {"hypotheses": [{"id": "h", "evidence_id": "nope", "target_type": "suspect", "target_id": "priya",
                     "stance": "clears"}]},
    {"hypotheses": [{"id": "h", "evidence_id": "cook", "target_type": "event", "target_id": "priya",
                     "stance": "clears"}]},
    {"facts": [{"kind": "assignment", "entity": "library", "suspect": "priya", "evidence_ids": ["nope"]}]},
])
def test_case_state_must_reference_this_case(browser, patch):
    acct = register(browser())
    r = save(acct, 0, patch, url=case_url())
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_progress"


def test_correct_accusation_closes_the_case_for_the_account_only(browser, seeded):
    acct = register(browser())
    answer = solution_of(seeded, CASE_PUZZLE[CASE])
    r = acct.client.post(f"/api/cases/{CASE}/accuse", json={"version": 1, "assignment": answer}, headers=acct.h)
    assert r.json()["correct"] is True
    p = acct.client.get(case_url(), params={"version": 1}).json()
    assert p["status"] == "solved" and p["completed"] is True
    assert p["culprit_name"] == r.json()["culprit_name"] == "Priya Nandakumar"
    assert p["epilogue"] == r.json()["epilogue"] and p["epilogue"]
    assert "culprit" not in json.dumps(p["state"]) and p["state"]["draft"] == {}  # never stored in the state
    # Another player has not solved it and sees nothing of the outcome.
    other = register(browser())
    q = other.client.get(case_url(), params={"version": 1}).json()
    assert q["culprit_name"] is None and q["epilogue"] is None and q["completed"] is False


def test_wrong_accusation_is_recorded_without_revealing_anything(browser, seeded):
    acct = register(browser())
    answer = solution_of(seeded, CASE_PUZZLE[CASE])
    wrong = dict(answer, library="tobias", kitchen="priya")
    r = acct.client.post(f"/api/cases/{CASE}/accuse", json={"version": 1, "assignment": wrong}, headers=acct.h)
    assert r.json()["correct"] is False
    p = acct.client.get(case_url(), params={"version": 1}).json()
    assert p["attempts"] == 1 and p["history"][0]["count"] == r.json()["contradicted_evidence_count"]
    assert p["culprit_name"] is None and p["epilogue"] is None


def test_case_hints_counted_and_restart(browser):
    acct = register(browser())
    assert acct.client.post(f"/api/cases/{CASE}/hint", json={"version": 1}, headers=acct.h).json()["status"] == "hint"
    assert save(acct, 0, {"notes": "keep", "draft": {"library": "priya"}}, url=case_url()).status_code == 200
    r = acct.client.post(f"{case_url()}/restart", json={"version": 1, "revision": 1}, headers=acct.h).json()
    assert r["state"] == {"notes": "keep", "draft": {}, "hypotheses": [], "facts": []} and r["hints_used"] == 0


# -------------------------------------------------------------- dashboard


def test_dashboard_lists_only_the_players_own_activity(browser, seeded):
    acct = register(browser())
    assert acct.client.get("/api/me/progress").json() == {"arena": [], "cases": []}
    cell = some_cell(puzzle(acct.client))
    save(acct, 0, {"marks": {cell: {"value": "yes", "source": "player"}}})
    acct.client.post(f"/api/cases/{CASE}/accuse",
                     json={"version": 1, "assignment": solution_of(seeded, CASE_PUZZLE[CASE])}, headers=acct.h)
    d = acct.client.get("/api/me/progress").json()
    (a,) = d["arena"]
    assert a["slug"] == SLUG and a["kind"] == "arena" and a["placed"] == 1 and a["total"] > 1
    assert a["is_current"] is True and a["current_version"] == 1 and a["status"] == "in_progress"
    (c,) = d["cases"]
    assert c["slug"] == CASE and c["completed"] is True and c["status"] == "solved" and c["attempts"] == 1
    assert register(browser()).client.get("/api/me/progress").json() == {"arena": [], "cases": []}


# ---------------------------------------------------------------- privacy


def test_public_apis_carry_no_account_or_progress_data(browser, seeded):
    acct = register(browser())
    save(acct, 0, {"notes": "PRIVATE-NOTE-MARKER"})
    for path in ("/api/arena/puzzles", f"/api/arena/puzzles/{SLUG}", "/api/cases", f"/api/cases/{CASE}"):
        for client in (acct.client, browser()):
            text = client.get(path).text
            assert "PRIVATE-NOTE-MARKER" not in text and acct.email not in text and acct.user["id"] not in text
            assert "revision" not in text and "csrf" not in text


def test_progress_responses_never_contain_the_solution(browser, seeded):
    acct = register(browser())
    solution = solution_of(seeded, SLUG)
    body = acct.client.get(arena_url(), params={"version": 1}).json()
    flat = json.dumps(body)
    assert "solution" not in flat and "definition" not in flat
    assert sum(1 for k, v in solution.items() if f'"{k}|{v}"' in flat) == 0
