"""Detective Mysteries API against a real (disposable) PostgreSQL database."""

import json

import pytest
from sqlalchemy import text

from app.content.detective_cases import DETECTIVE_CASES
from app.services.publishing import split_definition
from solver import parse_puzzle, solve
from tests.arena.conftest import attempt_count, solution_of
from tests.arena.test_api import walk_keys

pytestmark = pytest.mark.integration

CASES = {c.slug: c for c in DETECTIVE_CASES}
CULPRITS = {"wexcombe-sapphire": "Priya Nandakumar", "marlow-ledger": "Celeste Varga",
            "halvard-station": "Mateo Ruiz", "clockmakers-commission": "Bettina Cole",
            "lake-ondine-lanterns": "Gideon Pike", "forged-folio": "Jonas Mbeki",
            "night-train-vellmar": "Oswin Tarrant", "glasshouse-sabotage": "Silas Grey"}
# Easiest first, then by title: the order the list endpoint returns.
LISTED = ["clockmakers-commission", "wexcombe-sapphire", "lake-ondine-lanterns", "marlow-ledger",
          "night-train-vellmar", "halvard-station", "forged-folio", "glasshouse-sabotage"]
PRIVATE = {"solution", "definition", "epilogue", "content_hash", "validation_stats", "claim", "dossier", "trace"}


def assert_no_solution_pairs(payload, solution: dict[str, str]) -> None:
    """No mapping in the payload may hold two or more entity -> suspect answer pairs."""
    def mappings(v):
        if isinstance(v, dict):
            yield v
            for x in v.values():
                yield from mappings(x)
        elif isinstance(v, list):
            for x in v:
                yield from mappings(x)
    for m in mappings(payload):
        assert sum(1 for k, row in solution.items() if m.get(k) == row) <= 1, m


def answer(engine, slug):
    return solution_of(engine, CASES[slug].puzzle_slug)


def formal(slug):
    return parse_puzzle(split_definition(CASES[slug].definition)[0])


# ------------------------------------------------------------------ listing


def test_list_shows_published_cases_easiest_first(client):
    body = client.get("/api/cases").json()
    assert body["total"] == 8
    assert [c["slug"] for c in body["items"]] == LISTED
    wexcombe = next(c for c in body["items"] if c["slug"] == "wexcombe-sapphire")
    assert wexcombe == {
        "slug": "wexcombe-sapphire", "title": "The Wexcombe Sapphire",
        "summary": CASES["wexcombe-sapphire"].summary, "setting": "Country house", "difficulty": "easy",
        "version": 1, "suspect_count": 4, "evidence_count": 8, "key_evidence_count": 6, "event_count": 6,
        "question_count": 2, "verified": "UNIQUE",
    }


def test_list_pagination_and_bounds(client):
    page = client.get("/api/cases?limit=1&offset=2").json()
    assert [c["slug"] for c in page["items"]] == ["lake-ondine-lanterns"] and page["total"] == 8
    for bad in ("limit=0", "limit=51", "offset=-3"):
        assert client.get(f"/api/cases?{bad}").status_code == 422


def test_case_puzzles_stay_out_of_the_arena(client):
    slugs = [p["slug"] for p in client.get("/api/arena/puzzles").json()["items"]]
    assert not [s for s in slugs if s.startswith("case-")]
    assert client.get("/api/arena/puzzles/case-wexcombe-sapphire").status_code == 404
    r = client.post("/api/arena/puzzles/case-wexcombe-sapphire/check", json={"version": 1, "assignment": {}})
    assert r.status_code == 404


# ------------------------------------------------------------------- detail


def test_detail_contains_the_whole_case_file(client):
    d = client.get("/api/cases/wexcombe-sapphire").json()
    assert d["suspect_category"] == "suspect"
    assert [s["name"] for s in d["suspects"]] == ["Delphine Moreau", "Rufus Hale", "Priya Nandakumar", "Tobias Wren"]
    assert d["suspects"][2]["alibi"] == "\"I was admiring the orchids in the conservatory.\""
    by_id = {e["id"]: e for e in d["evidence"]}
    assert by_id["cook"]["constraint_ids"] == ["c1"] and by_id["cook"]["affects_solution"] is True
    assert by_id["glass"]["constraint_ids"] == [] and by_id["glass"]["affects_solution"] is False
    assert [q["category"] for q in d["questions"]] == ["room", "arrival"]
    assert d["questions"][1]["ordered"] is True
    assert [o["name"] for o in d["questions"][0]["options"]] == ["Library", "Conservatory", "Kitchen", "Terrace"]
    assert d["culprit"] == {"category": "room", "entity": "library", "entity_name": "Library",
                            "question": "Who took the Wexcombe Sapphire?",
                            "rule": CASES["wexcombe-sapphire"].dossier["culprit"]["rule"]}


def test_timeline_lists_known_order_first_and_flags_unknown_order(client):
    timeline = client.get("/api/cases/wexcombe-sapphire").json()["timeline"]
    known = [e for e in timeline if e["sequence"] is not None]
    assert [e["sequence"] for e in known] == sorted(e["sequence"] for e in known)
    assert timeline[-1]["id"] == "exit"
    assert timeline[-1]["sequence"] is None and timeline[-1]["certainty"] == "unknown"


@pytest.mark.parametrize("slug", list(CASES))
def test_evidence_suspect_and_timeline_references_resolve(client, slug):
    d = client.get(f"/api/cases/{slug}").json()
    suspects = {s["id"] for s in d["suspects"]}
    events = {e["id"] for e in d["timeline"]}
    locations = {loc["id"] for loc in d["locations"]}
    constraint_ids = {c.id for c in formal(slug).constraints}
    covered = set()
    for e in d["evidence"]:
        assert set(e["suspect_ids"]) <= suspects and set(e["event_ids"]) <= events
        assert e["location_id"] is None or e["location_id"] in locations
        assert set(e["constraint_ids"]) <= constraint_ids
        covered |= set(e["constraint_ids"])
    assert covered == constraint_ids  # every formal fact is backed by evidence
    for rel in d["relationships"]:
        assert {rel["a"], rel["b"]} <= suspects


def test_unknown_malformed_and_unpublished_cases(client, seeded):
    r = client.get("/api/cases/no-such-case")
    assert r.status_code == 404 and r.json()["error"]["code"] == "case_not_found"
    assert client.get("/api/cases/Not_A_Slug").status_code == 422
    with seeded.begin() as conn:
        conn.execute(text("UPDATE cases SET status = 'draft' WHERE slug = 'marlow-ledger'"))
    try:
        assert client.get("/api/cases/marlow-ledger").status_code == 404
        assert client.post("/api/cases/marlow-ledger/hint", json={"version": 1}).status_code == 404
        assert "marlow-ledger" not in [c["slug"] for c in client.get("/api/cases").json()["items"]]
    finally:
        with seeded.begin() as conn:
            conn.execute(text("UPDATE cases SET status = 'published' WHERE slug = 'marlow-ledger'"))


# ------------------------------------------------------------------ leakage


@pytest.mark.parametrize("slug", list(CASES))
def test_public_responses_do_not_leak_the_answer(client, seeded, slug):
    solution = answer(seeded, slug)
    listing = client.get("/api/cases").json()
    detail = client.get(f"/api/cases/{slug}").json()
    for payload in (listing, detail):
        assert not walk_keys(payload) & PRIVATE
        assert_no_solution_pairs(payload, solution)
    assert CASES[slug].dossier["epilogue"] not in json.dumps(detail)
    hint = client.post(f"/api/cases/{slug}/hint", json={"version": 1}).json()
    assert not walk_keys(hint) & PRIVATE
    wrong = client.post(f"/api/cases/{slug}/accuse",
                        json={"version": 1, "assignment": _wrong(slug, solution)}).json()
    assert wrong["correct"] is False
    assert wrong["culprit_name"] is None and wrong["epilogue"] is None
    assert CULPRITS[slug] not in json.dumps(wrong)


def test_openapi_schemas_have_no_private_fields(client):
    schemas = client.get("/api/openapi.json").json()["components"]["schemas"]
    for name in ("CaseSummary", "CaseList", "CaseDetail", "SuspectOut", "EvidenceOut", "EventOut", "QuestionOut",
                 "CulpritOut", "CaseHintResponse", "CaseHintDetail"):
        assert not set(schemas[name]["properties"]) & {"solution", "definition", "epilogue", "dossier"}, name


def _wrong(slug: str, solution: dict[str, str]) -> dict[str, str]:
    """Swap the rows of two entities of the same category: structurally valid, wrong."""
    category = next(c for c in formal(slug).categories if c.id != formal(slug).anchor_category.id)
    a, b = category.entities[0].id, category.entities[1].id
    return dict(solution, **{a: solution[b], b: solution[a]})


# --------------------------------------------------------------- accusation


@pytest.mark.parametrize("slug", list(CASES))
def test_correct_accusation_closes_the_case(client, seeded, slug):
    before = attempt_count(seeded)
    r = client.post(f"/api/cases/{slug}/accuse", json={"version": 1, "assignment": answer(seeded, slug)})
    assert r.status_code == 200
    body = r.json()
    assert body["correct"] is True and body["contradicted_evidence_count"] == 0
    assert body["culprit_name"] == CULPRITS[slug]
    assert body["epilogue"] == CASES[slug].dossier["epilogue"]
    assert attempt_count(seeded) == before + 1


def test_wrong_accusation_reveals_only_a_count(client, seeded):
    solution = answer(seeded, "wexcombe-sapphire")
    wrong = dict(solution, library="tobias", kitchen="priya")
    before = attempt_count(seeded)
    body = client.post("/api/cases/wexcombe-sapphire/accuse", json={"version": 1, "assignment": wrong}).json()
    assert body["correct"] is False and body["contradicted_evidence_count"] == 1
    assert "Priya" not in body["message"] and "library" not in body["message"].lower()
    assert attempt_count(seeded) == before + 1


@pytest.mark.parametrize(
    "payload, status, code",
    [
        ({"assignment": {}}, 422, "validation_error"),
        ({"version": 1, "assignment": {}, "solved": True}, 422, "validation_error"),
        ({"version": 1, "assignment": {"ghost": "priya"}}, 422, "invalid_reference"),
        ({"version": 1, "assignment": {"priya": "rufus"}}, 422, "invalid_reference"),
        ({"version": 1, "assignment": {"library": "priya"}}, 422, "incomplete_assignment"),
        ({"version": 1, "assignment": {"library": "priya", "conservatory": "priya", "kitchen": "tobias",
                                       "terrace": "rufus", "first": "tobias", "second": "rufus",
                                       "third": "priya", "fourth": "delphine"}}, 422, "duplicate_row"),
        ({"version": 7, "assignment": {}}, 409, "version_mismatch"),
    ],
    ids=["no-version", "client-claims-solved", "unknown-entity", "suspect-key", "incomplete", "duplicate", "stale"],
)
def test_malformed_accusations_are_rejected_and_not_recorded(client, seeded, payload, status, code):
    before = attempt_count(seeded)
    r = client.post("/api/cases/wexcombe-sapphire/accuse", json=payload)
    assert r.status_code == status and r.json()["error"]["code"] == code
    assert attempt_count(seeded) == before


# -------------------------------------------------------------------- hints


def test_first_hint_is_a_forced_solver_deduction_linked_to_evidence(client):
    first = next(t for t in solve(split_definition(CASES["halvard-station"].definition)[0]).trace if t.is_forced)
    body = client.post("/api/cases/halvard-station/hint", json={"version": 1}).json()
    assert body["status"] == "hint"
    h = body["hint"]
    assert (h["kind"], h["entity"], h["suspect"]) == (first.kind, first.entity, first.row)
    evidence = {e["id"]: e for e in client.get("/api/cases/halvard-station").json()["evidence"]}
    for eid in h["evidence_ids"]:
        assert set(first.constraint_ids) & set(evidence[eid]["constraint_ids"])
    assert "Keycard register" in h["explanation"]


@pytest.mark.parametrize("slug, fully_forced", [("wexcombe-sapphire", True), ("halvard-station", False)])
def test_following_hints_never_guesses_and_ends_honestly(client, slug, fully_forced):
    forced = {(t.kind, t.entity, t.row) for t in solve(split_definition(CASES[slug].definition)[0]).trace
              if t.is_forced}
    placed, ruled_out = {}, []
    for _ in range(120):
        body = client.post(f"/api/cases/{slug}/hint",
                           json={"version": 1, "placed": placed, "ruled_out": ruled_out}).json()
        if body["status"] == "none":
            break
        assert body["status"] == "hint"
        h = body["hint"]
        assert (h["kind"], h["entity"], h["suspect"]) in forced
        if h["kind"] == "elimination":
            ruled_out.append([h["entity"], h["suspect"]])
        else:
            placed[h["entity"]] = h["suspect"]
    assert body["status"] == "none" and body["hint"] is None
    expected = "everything the evidence proves" if fully_forced else "reasoning by cases"
    assert expected in body["message"]


def test_contradictory_working_theory_is_flagged(client):
    body = client.post("/api/cases/wexcombe-sapphire/hint",
                       json={"version": 1, "placed": {"kitchen": "priya"}}).json()
    assert body["status"] == "conflict"
    assert body["hint"]["entity"] == "kitchen" and body["hint"]["evidence_ids"] == ["cook"]


def test_hint_input_is_validated(client):
    r = client.post("/api/cases/wexcombe-sapphire/hint", json={"version": 1, "placed": {"ghost": "priya"}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_reference"
    assert client.post("/api/cases/wexcombe-sapphire/hint", json={"version": 3}).status_code == 409
