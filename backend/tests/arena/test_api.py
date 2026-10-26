"""Arena API against a real (disposable) PostgreSQL database."""

import pytest
from sqlalchemy import text

from solver import solve
from solver.examples import GARDEN_PARTY, MIDNIGHT_RACE
from tests.arena.conftest import attempt_count, solution_of

pytestmark = pytest.mark.integration

# Every shipped puzzle, easiest first, in the order the list endpoint returns them
# (difficulty, then title).
SLUGS = ["bakery-rush", "garden-party", "missing-trophy", "spice-market",
         "museum-night-rounds", "platform-departures", "tea-room-rumours", "midnight-race",
         "rooftop-observatory", "stolen-locket",
         "cartographers-guild", "ferrow-isle-ferry", "harbour-regatta", "lighthouse-watch"]
PRIVATE_KEYS = {"solution", "definition", "constraints", "constraint_ids", "content_hash",
                "validation_stats", "validation_status", "claim", "assignment", "trace"}


def walk_keys(value) -> set[str]:
    if isinstance(value, dict):
        keys = set(value)
        for v in value.values():
            keys |= walk_keys(v)
        return keys
    if isinstance(value, list):
        return set().union(*(walk_keys(v) for v in value)) if value else set()
    return set()


def assert_no_solution_leak(payload, solution: dict[str, str]) -> None:
    assert not walk_keys(payload) & PRIVATE_KEYS
    # No mapping in the payload may contain the solution's entity -> row pairs.
    def mappings(v):
        if isinstance(v, dict):
            yield v
            for x in v.values():
                yield from mappings(x)
        elif isinstance(v, list):
            for x in v:
                yield from mappings(x)
    for m in mappings(payload):
        overlap = sum(1 for k, row in solution.items() if m.get(k) == row)
        assert overlap <= 1, f"payload contains {overlap} solution pairs: {m}"


# --------------------------------------------------------------------- listing


def test_list_returns_published_puzzles_easiest_first(client):
    body = client.get("/api/arena/puzzles").json()
    assert body["total"] == 14 and body["limit"] == 20 and body["offset"] == 0
    assert [p["slug"] for p in body["items"]] == SLUGS
    garden = next(p for p in body["items"] if p["slug"] == "garden-party")
    assert garden == {
        "slug": "garden-party", "title": "The Garden Party",
        "summary": "Three guests, three pets, three drinks. Who brought what?",
        "difficulty": "easy", "puzzle_type": "grid", "version": 1,
        "size_label": "3 x 3", "clue_count": 4, "verified": "UNIQUE",
    }


def test_list_pagination_and_bounds(client):
    page = client.get("/api/arena/puzzles?limit=2&offset=1").json()
    assert [p["slug"] for p in page["items"]] == ["garden-party", "missing-trophy"]
    assert page["total"] == 14 and page["limit"] == 2 and page["offset"] == 1
    assert client.get("/api/arena/puzzles?offset=20").json()["items"] == []
    for bad in ("limit=0", "limit=51", "offset=-1", "limit=abc"):
        r = client.get(f"/api/arena/puzzles?{bad}")
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


# ---------------------------------------------------------------------- detail


def test_detail_has_everything_needed_to_play(client):
    body = client.get("/api/arena/puzzles/garden-party").json()
    assert body["version"] == 1 and body["verified"] == "UNIQUE"
    assert body["grid"]["anchor"] == "person"
    assert [c["id"] for c in body["grid"]["categories"]] == ["person", "pet", "drink"]
    assert body["grid"]["categories"][1]["entities"][0] == {"id": "cat", "name": "Cat"}
    assert [c["number"] for c in body["clues"]] == [1, 2, 3, 4]
    assert body["clues"][0] == {"id": "c1", "number": 1, "text": "Alice is allergic to cats.", "statements": []}


def test_truth_puzzle_detail_lists_statements_with_speakers(client):
    clues = client.get("/api/arena/puzzles/stolen-locket").json()["clues"]
    statements = clues[0]["statements"]
    assert [(s["speaker_name"], s["text"]) for s in statements] == [
        ("Ava", "Ben is the thief."), ("Ben", "I am not the thief."), ("Cal", "Ava is not the thief."),
    ]


def test_unknown_and_malformed_slugs(client):
    r = client.get("/api/arena/puzzles/no-such-puzzle")
    assert r.status_code == 404 and r.json()["error"]["code"] == "puzzle_not_found"
    assert client.get("/api/arena/puzzles/Bad_Slug!").status_code == 422


def test_unpublished_puzzles_are_invisible(client, seeded):
    with seeded.begin() as conn:
        conn.execute(text("UPDATE puzzles SET status = 'draft' WHERE slug = 'lighthouse-watch'"))
    try:
        assert client.get("/api/arena/puzzles/lighthouse-watch").status_code == 404
        assert "lighthouse-watch" not in [p["slug"] for p in client.get("/api/arena/puzzles").json()["items"]]
        r = client.post("/api/arena/puzzles/lighthouse-watch/hint", json={"version": 1})
        assert r.status_code == 404
    finally:
        with seeded.begin() as conn:
            conn.execute(text("UPDATE puzzles SET status = 'published' WHERE slug = 'lighthouse-watch'"))


# --------------------------------------------------------------------- leakage


@pytest.mark.parametrize("slug", SLUGS)
def test_public_responses_never_contain_the_solution(client, seeded, slug):
    solution = solution_of(seeded, slug)
    assert_no_solution_leak(client.get("/api/arena/puzzles").json(), solution)
    assert_no_solution_leak(client.get(f"/api/arena/puzzles/{slug}").json(), solution)
    assert_no_solution_leak(client.post(f"/api/arena/puzzles/{slug}/check",
                                        json={"version": 1, "assignment": solution}).json(), solution)
    hint = client.post(f"/api/arena/puzzles/{slug}/hint", json={"version": 1}).json()
    assert not walk_keys(hint) & (PRIVATE_KEYS - {"assignment"})


def test_openapi_public_schemas_have_no_private_fields(client):
    schemas = client.get("/api/openapi.json").json()["components"]["schemas"]
    for name in ("PuzzleSummary", "PuzzleList", "PuzzleDetail", "Clue", "Grid", "CheckResponse", "HintResponse",
                 "HintDetail"):
        assert not walk_keys(schemas[name]["properties"]) & {"solution", "definition", "constraints", "content_hash"}


# ---------------------------------------------------------------- answer check


def test_correct_answer_is_accepted_and_recorded(client, seeded):
    before = attempt_count(seeded)
    r = client.post("/api/arena/puzzles/garden-party/check",
                    json={"version": 1, "assignment": solution_of(seeded, "garden-party")})
    assert r.status_code == 200
    assert r.json() == {"correct": True, "message": "Solved! Every clue is satisfied.", "broken_clue_count": 0}
    assert attempt_count(seeded) == before + 1


@pytest.mark.parametrize("slug", SLUGS)
def test_every_seed_puzzle_accepts_its_solution(client, seeded, slug):
    r = client.post(f"/api/arena/puzzles/{slug}/check", json={"version": 1, "assignment": solution_of(seeded, slug)})
    assert r.json()["correct"] is True


def test_wrong_answer_reports_only_a_count(client, seeded):
    answer = dict(solution_of(seeded, "garden-party"))
    answer["coffee"], answer["juice"] = answer["juice"], answer["coffee"]  # breaks "Alice never drinks juice"
    before = attempt_count(seeded)
    r = client.post("/api/arena/puzzles/garden-party/check", json={"version": 1, "assignment": answer})
    assert r.status_code == 200
    body = r.json()
    assert body["correct"] is False and body["broken_clue_count"] == 1
    assert set(body) == {"correct", "message", "broken_clue_count"}
    assert attempt_count(seeded) == before + 1
    with seeded.connect() as conn:
        assert conn.execute(text("SELECT is_correct FROM puzzle_attempts ORDER BY id DESC LIMIT 1")).scalar() is False


@pytest.mark.parametrize(
    "payload, status, code",
    [
        ({"assignment": {}}, 422, "validation_error"),                                   # missing version
        ({"version": 1}, 422, "validation_error"),                                       # missing assignment
        ({"version": 1, "assignment": {"dog": "alice"}, "solved": True}, 422, "validation_error"),
        ({"version": 1, "assignment": ["dog", "alice"]}, 422, "validation_error"),
        ({"version": 1, "assignment": {"dog alice": "x"}}, 422, "validation_error"),     # bad id format
        ({"version": 1, "assignment": {"unicorn": "alice"}}, 422, "invalid_reference"),
        ({"version": 1, "assignment": {"alice": "bob"}}, 422, "invalid_reference"),       # rows are fixed
        ({"version": 1, "assignment": {"dog": "dave"}}, 422, "invalid_reference"),
        ({"version": 1, "assignment": {"dog": "alice"}}, 422, "incomplete_assignment"),
        ({"version": 1, "assignment": {"dog": "alice", "cat": "alice", "fish": "bob",
                                       "tea": "alice", "coffee": "bob", "juice": "cara"}}, 422, "duplicate_row"),
        ({"version": 2, "assignment": {}}, 409, "version_mismatch"),
    ],
    ids=["no-version", "no-assignment", "client-claims-solved", "list", "bad-id", "unknown-entity", "anchor-key",
         "unknown-row", "incomplete", "duplicate-row", "stale-version"],
)
def test_malformed_submissions_are_rejected_and_not_recorded(client, seeded, payload, status, code):
    before = attempt_count(seeded)
    r = client.post("/api/arena/puzzles/garden-party/check", json=payload)
    assert r.status_code == status, r.text
    assert r.json()["error"]["code"] == code
    assert attempt_count(seeded) == before


def test_incomplete_submission_says_how_many_are_missing(client):
    r = client.post("/api/arena/puzzles/garden-party/check", json={"version": 1, "assignment": {"dog": "alice"}})
    assert r.json()["error"]["details"] == {"missing_count": 5}


def test_oversized_requests_are_rejected(client):
    huge = {"version": 1, "assignment": {f"e{i}": "alice" for i in range(97)}}
    assert client.post("/api/arena/puzzles/garden-party/check", json=huge).status_code == 422
    blob = b'{"version": 1, "assignment": {}}' + b" " * (70 * 1024)
    r = client.post("/api/arena/puzzles/garden-party/check", content=blob,
                    headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"


# ----------------------------------------------------------------------- hints


def test_first_hint_is_the_solvers_first_forced_deduction(client):
    expected = next(t for t in solve(GARDEN_PARTY).trace if t.is_forced)
    body = client.post("/api/arena/puzzles/garden-party/hint", json={"version": 1}).json()
    assert body["status"] == "hint"
    hint = body["hint"]
    assert (hint["kind"], hint["entity"], hint["row"]) == (expected.kind, expected.entity, expected.row)
    assert hint["clue_ids"] == ["c1"] and hint["rule"] is None
    assert hint["explanation"] == "Cat is not with Alice: clue 1: Alice and Cat are apart."


def test_hints_skip_known_marks_and_never_guess(client):
    """Follow hints to the end; each must be a forced (level-0) solver deduction."""
    for slug, definition_fixture in (("garden-party", GARDEN_PARTY),):  # fully forced puzzle
        forced = {(t.kind, t.entity, t.row) for t in solve(definition_fixture).trace if t.is_forced}
        placed: dict[str, str] = {}
        ruled_out: list[list[str]] = []
        seen = set()
        for _ in range(100):
            body = client.post(f"/api/arena/puzzles/{slug}/hint",
                               json={"version": 1, "placed": placed, "ruled_out": ruled_out}).json()
            if body["status"] == "none":
                break
            assert body["status"] == "hint"
            h = body["hint"]
            key = (h["kind"], h["entity"], h["row"])
            assert key in forced and key not in seen
            seen.add(key)
            if h["kind"] == "elimination":
                ruled_out.append([h["entity"], h["row"]])
            else:
                placed[h["entity"]] = h["row"]
        assert body["status"] == "none" and body["hint"] is None
        assert "everything the clues prove" in body["message"]


def test_hint_uses_general_rule_when_no_single_clue_applies(client):
    # After the first two clues' eliminations, garden-party uses the
    # one-pet-per-person rule; find any such hint by walking forward.
    placed, ruled_out = {}, []
    for _ in range(40):
        h = client.post("/api/arena/puzzles/garden-party/hint",
                        json={"version": 1, "placed": placed, "ruled_out": ruled_out}).json()["hint"]
        if h is None:
            pytest.fail("no rule-based hint found")
        if h["rule"]:
            assert h["rule"].startswith("Each person has exactly one ") and h["clue_ids"] == []
            return
        if h["kind"] == "elimination":
            ruled_out.append([h["entity"], h["row"]])
        else:
            placed[h["entity"]] = h["row"]


def test_conflicting_mark_is_pointed_out(client):
    body = client.post("/api/arena/puzzles/garden-party/hint",
                       json={"version": 1, "placed": {"cat": "alice"}}).json()
    assert body["status"] == "conflict"
    assert (body["hint"]["entity"], body["hint"]["row"]) == ("cat", "alice")


def test_puzzle_needing_case_analysis_says_so_instead_of_guessing(client):
    result = solve(MIDNIGHT_RACE)
    assert result.stats.nodes > 0  # midnight-race needs search beyond the forced steps
    placed = {t.entity: t.row for t in result.trace if t.is_forced and t.kind == "assignment"}
    ruled_out = [[t.entity, t.row] for t in result.trace if t.is_forced and t.kind == "elimination"]
    body = client.post("/api/arena/puzzles/midnight-race/hint",
                       json={"version": 1, "placed": placed, "ruled_out": ruled_out}).json()
    assert body["status"] == "none" and body["hint"] is None
    assert "reasoning by cases" in body["message"]


def test_hint_rejects_unknown_references(client):
    r = client.post("/api/arena/puzzles/garden-party/hint", json={"version": 1, "ruled_out": [["ghost", "alice"]]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_reference"
    r = client.post("/api/arena/puzzles/garden-party/hint", json={"version": 9})
    assert r.status_code == 409
