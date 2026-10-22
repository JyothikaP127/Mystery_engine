"""Failure handling: database outages, corrupt data, and failed transactions."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.main import create_app
from app.services.arena import clear_hint_cache
from tests.arena.conftest import attempt_count, reset_and_seed, solution_of
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


def test_database_outage_returns_503_without_details(unreachable_db_client):
    for method, path, body in (
        ("get", "/api/arena/puzzles", None),
        ("get", "/api/arena/puzzles/garden-party", None),
        ("post", "/api/arena/puzzles/garden-party/check", {"version": 1, "assignment": {}}),
    ):
        r = getattr(unreachable_db_client, method)(path, **({"json": body} if body else {}))
        assert r.status_code == 503, path
        assert r.json() == {"error": {"code": "database_unavailable",
                                      "message": "The database is temporarily unavailable. Please try again shortly."}}
        for secret in ("not-a-real-password", "tester", "127.0.0.1", "psycopg", "Traceback"):
            assert secret not in r.text


def test_corrupt_stored_definition_is_reported_safely(fresh, db_url):
    with fresh.begin() as conn:
        conn.execute(text("UPDATE puzzle_versions SET definition = '{\"broken\": true}' "
                          "WHERE puzzle_id = (SELECT id FROM puzzles WHERE slug = 'garden-party')"))
    clear_hint_cache()
    with TestClient(create_app(make_settings(database_url=db_url))) as client:
        r = client.get("/api/arena/puzzles/garden-party")
        assert r.status_code == 503 and r.json()["error"]["code"] == "puzzle_unavailable"
        assert "broken" not in r.text
        assert client.get("/api/arena/puzzles/midnight-race").status_code == 200  # others unaffected
    reset_and_seed(fresh)


def test_failed_commit_leaves_no_attempt_and_the_app_recovers(fresh, db_url, monkeypatch):
    answer = solution_of(fresh, "garden-party")
    before = attempt_count(fresh)
    real_commit = Session.commit

    def failing_commit(self):
        raise OperationalError("COMMIT", {}, Exception("connection lost"))

    with TestClient(create_app(make_settings(database_url=db_url))) as client:
        monkeypatch.setattr(Session, "commit", failing_commit)
        r = client.post("/api/arena/puzzles/garden-party/check", json={"version": 1, "assignment": answer})
        assert r.status_code == 503 and "connection lost" not in r.text
        monkeypatch.setattr(Session, "commit", real_commit)
        assert attempt_count(fresh) == before  # nothing half-written
        r = client.post("/api/arena/puzzles/garden-party/check", json={"version": 1, "assignment": answer})
        assert r.status_code == 200 and r.json()["correct"] is True
    assert attempt_count(fresh) == before + 1
