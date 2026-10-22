"""Arena logic that needs no database."""

import asyncio
import json

import pytest

from app.core.errors import AppError
from app.core.limits import BodySizeLimitMiddleware
from app.services.arena import LoadedPuzzle, validate_assignment
from app.services.publishing import PublishError, split_definition
from solver import parse_puzzle
from solver.examples import GARDEN_PARTY, STOLEN_LOCKET


def loaded(definition) -> LoadedPuzzle:
    formal, clues = split_definition(definition)
    return LoadedPuzzle(puzzle_id=1, version_id=1, version=1, content_hash="h", slug="x", title="t", summary="s",
                        instructions="i", difficulty="easy", puzzle_type="grid",
                        definition=parse_puzzle(formal), clues=clues)


def test_split_definition_separates_clues_from_constraints():
    formal, clues = split_definition(STOLEN_LOCKET)
    assert "text" not in json.dumps(formal["constraints"])
    assert clues[0]["constraint_ids"] == ["t1"]
    assert [s["speaker"] for s in clues[0]["statements"]] == ["ava", "ben", "cal"]
    assert STOLEN_LOCKET["constraints"][0]["text"]  # the input was not modified


def test_split_definition_requires_clue_text():
    with pytest.raises(PublishError):
        split_definition({"constraints": [{"id": "c1", "type": "same", "a": "x", "b": "y"}]})


def test_validate_assignment_returns_full_assignment():
    p = loaded(GARDEN_PARTY)
    full = validate_assignment(p, {"dog": "alice", "fish": "bob", "cat": "cara",
                                   "coffee": "alice", "juice": "bob", "tea": "cara"})
    assert full["alice"] == "alice" and full["dog"] == "alice" and len(full) == 9


def test_validate_assignment_error_codes():
    p = loaded(GARDEN_PARTY)
    cases = {
        "invalid_reference": {"ghost": "alice"},
        "incomplete_assignment": {"dog": "alice"},
        "duplicate_row": {"dog": "alice", "cat": "alice", "fish": "bob",
                          "tea": "alice", "coffee": "bob", "juice": "cara"},
    }
    for code, assignment in cases.items():
        with pytest.raises(AppError) as excinfo:
            validate_assignment(p, assignment)
        assert excinfo.value.code == code and excinfo.value.status_code == 422


def _run_middleware(body_chunks, headers, limit=100):
    calls = {"app": False}
    sent = []

    async def app(scope, receive, send):
        calls["app"] = True
        while True:
            message = await receive()
            if not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    chunks = list(body_chunks)

    async def receive():
        body = chunks.pop(0)
        return {"type": "http.request", "body": body, "more_body": bool(chunks)}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "headers": headers}
    asyncio.run(BodySizeLimitMiddleware(app, limit)(scope, receive, send))
    return sent[0]["status"], calls["app"]


def test_body_limit_checks_declared_length():
    assert _run_middleware([b"x" * 10], [(b"content-length", b"500")]) == (413, False)
    assert _run_middleware([b"x" * 10], [(b"content-length", b"10")]) == (200, True)


def test_body_limit_checks_streamed_bodies_without_length():
    status, _ = _run_middleware([b"x" * 60, b"x" * 60], [])
    assert status == 413
    assert _run_middleware([b"x" * 40, b"x" * 40], [])[0] == 200
