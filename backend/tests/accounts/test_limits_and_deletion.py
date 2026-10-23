"""Rate limiting (shared through PostgreSQL) and account deletion."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import create_app
from tests.accounts.conftest import PASSWORD, register, unique_email
from tests.conftest import make_settings

pytestmark = pytest.mark.integration


@pytest.fixture
def strict_apps(seeded, db_url, engine):
    """Two app instances (like two workers) with small limits and their own engines."""
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE auth_rate_limits"))
    settings = make_settings(database_url=db_url, auth_max_failures_per_account=3,
                             auth_max_failures_per_client=6, auth_max_registrations_per_client=2)
    apps = [create_app(settings), create_app(settings)]
    clients = [TestClient(a) for a in apps]
    for c in clients:
        c.__enter__()
    yield clients
    for c in clients:
        c.__exit__(None, None, None)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE auth_rate_limits"))


def _login(c, email, password):
    return c.post("/api/auth/login", json={"email": email, "password": password})


def test_account_lockout_is_shared_across_workers_and_blocks_even_the_right_password(strict_apps, engine):
    w1, w2 = strict_apps
    with engine.begin() as conn:  # registration counts per client; give the account a clean start
        conn.execute(text("TRUNCATE auth_rate_limits"))
    acct = register(w1)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE auth_rate_limits"))
    assert _login(w1, acct.email, "wrong password 1").status_code == 401
    assert _login(w2, acct.email, "wrong password 2").status_code == 401  # other worker, same counter
    assert _login(w1, acct.email, "wrong password 3").status_code == 401
    blocked = _login(w2, acct.email, PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_attempts"
    assert int(blocked.headers["retry-after"]) > 0
    # Buckets are hashed: no email address is stored in the counter table.
    with engine.connect() as conn:
        buckets = [r[0] for r in conn.execute(text("SELECT bucket FROM auth_rate_limits"))]
    assert buckets and all(len(b) == 64 and "@" not in b for b in buckets)


def test_successful_sign_in_resets_the_account_counter(strict_apps, engine):
    w1, _ = strict_apps
    acct = register(w1)
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE auth_rate_limits"))
    for i in range(2):
        assert _login(w1, acct.email, f"wrong password {i}").status_code == 401
    assert _login(w1, acct.email, PASSWORD).status_code == 200
    for i in range(2):
        assert _login(w1, acct.email, f"wrong again {i}").status_code == 401
    assert _login(w1, acct.email, PASSWORD).status_code == 200


def test_per_client_limit_covers_many_different_emails(strict_apps):
    w1, _ = strict_apps
    for i in range(6):
        assert _login(w1, unique_email(f"spray{i}"), "guess password 1").status_code == 401
    assert _login(w1, unique_email("spray-last"), "guess password 1").status_code == 429


def test_registration_is_rate_limited_per_client(strict_apps):
    w1, w2 = strict_apps
    body = lambda: {"email": unique_email(), "password": PASSWORD, "display_name": "R"}  # noqa: E731
    assert w1.post("/api/auth/register", json=body()).status_code == 201
    assert w2.post("/api/auth/register", json=body()).status_code == 201
    r = w1.post("/api/auth/register", json=body())
    assert r.status_code == 429 and "retry-after" in r.headers


def test_password_change_failures_are_rate_limited(strict_apps, engine):
    w1, _ = strict_apps
    acct = register(w1)
    for _ in range(3):
        r = w1.post("/api/account/password", json={"current_password": "bad guess 123",
                                                   "new_password": "new password 123"}, headers=acct.h)
        assert r.status_code == 422
    r = w1.post("/api/account/password", json={"current_password": PASSWORD, "new_password": "new password 123"},
                headers=acct.h)
    assert r.status_code == 429


# ------------------------------------------------------------------ deletion


def _count(engine, sql, **params) -> int:
    with engine.connect() as conn:
        return conn.execute(text(sql), params).scalar_one()


def test_account_deletion_removes_owned_data_and_keeps_shared_content(browser, engine):
    c = browser()
    acct = register(c)
    uid = acct.user["id"]
    # Some owned data: saved progress, an answer check, and a Lab draft.
    detail = c.get("/api/arena/puzzles/garden-party").json()
    assert c.put("/api/me/arena/garden-party/progress",
                 json={"version": detail["version"], "revision": 0, "state": {"notes": "mine"}},
                 headers=acct.h).status_code == 200
    assert c.post("/api/lab/drafts", json={}, headers=acct.h).status_code == 201
    puzzles_before = _count(engine, "SELECT count(*) FROM puzzle_versions")
    attempts_before = _count(engine, "SELECT count(*) FROM puzzle_attempts")

    assert c.post("/api/account/delete", json={"password": PASSWORD}, headers=acct.h).status_code == 422  # no phrase
    wrong = c.post("/api/account/delete", json={"password": "not my password", "confirm": "delete my account"},
                   headers=acct.h)
    assert wrong.status_code == 422
    assert c.post("/api/account/delete", json={"password": PASSWORD, "confirm": "delete my account"}).status_code == 403
    assert _count(engine, "SELECT count(*) FROM users WHERE id = :u", u=uid) == 1

    r = c.post("/api/account/delete", json={"password": PASSWORD, "confirm": "delete my account"}, headers=acct.h)
    assert r.status_code == 204
    for table in ("users WHERE id", "user_sessions WHERE user_id", "arena_progress WHERE user_id",
                  "case_progress WHERE user_id", "lab_drafts WHERE owner_id"):
        assert _count(engine, f"SELECT count(*) FROM {table} = :u", u=uid) == 0, table
    assert _count(engine, "SELECT count(*) FROM puzzle_versions") == puzzles_before  # shared content kept
    assert _count(engine, "SELECT count(*) FROM puzzle_attempts") == attempts_before
    assert c.get("/api/auth/me").status_code == 401
    assert browser().post("/api/auth/login", json={"email": acct.email, "password": PASSWORD}).status_code == 401
    # The email address can be registered again afterwards.
    register(browser(), acct.email)
