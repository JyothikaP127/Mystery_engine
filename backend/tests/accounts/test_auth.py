"""Registration, sign-in, sessions, sign-out, CSRF, origin checks, and settings."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core import security
from app.models.user import User, UserSession
from tests.accounts.conftest import PASSWORD, cookie_value, register, unique_email

pytestmark = pytest.mark.integration


def _user_row(engine, email):
    with Session(engine) as s:
        return s.scalars(select(User).where(User.email == email)).one_or_none()


def _sessions(engine, user_id):
    with Session(engine) as s:
        return s.scalars(select(UserSession).where(UserSession.user_id == user_id).order_by(UserSession.id)).all()


def _errors_by_field(body) -> dict:
    return {d["loc"][-1]: d["msg"] for d in body["error"]["details"]}


# --------------------------------------------------------------- registration


def test_registration_creates_an_account_signs_in_and_stores_only_a_hash(browser, engine):
    c = browser()
    email = unique_email()
    r = c.post("/api/auth/register", json={"email": f"  {email.upper()} ", "password": PASSWORD,
                                           "display_name": "  Ada   Lovelace "})
    assert r.status_code == 201
    body = r.json()
    assert body["authenticated"] is True
    assert body["user"]["email"] == email  # trimmed and lower-cased
    assert body["user"]["display_name"] == "Ada Lovelace"
    assert set(body["user"]) == {"id", "email", "display_name", "created_at"}
    assert body["csrf_token"] and len(body["csrf_token"]) == 64

    cookie = r.headers["set-cookie"]
    assert "mystery_session=" in cookie and "HttpOnly" in cookie and "Path=/api" in cookie
    assert "samesite=lax" in cookie.lower()
    assert "Secure" not in cookie  # local HTTP; production forces Secure (see test_config)
    token = cookie_value(c)
    assert token not in r.text  # the session id is only in the cookie

    row = _user_row(engine, email)
    assert row.password_hash.startswith("$argon2id$") and PASSWORD not in row.password_hash
    sessions = _sessions(engine, row.id)
    assert len(sessions) == 1 and sessions[0].token_hash == security.token_hash(token)
    assert token not in sessions[0].token_hash
    assert c.get("/api/auth/me").json()["email"] == email


@pytest.mark.parametrize("payload, field", [
    ({"email": "not-an-email"}, "email"),
    ({"email": ""}, "email"),
    ({"email": "a" * 250 + "@example.test"}, "email"),
    ({"password": "short1"}, "password"),
    ({"password": "password123"}, "password"),
    ({"password": "EnigmaVerse"}, "password"),  # the site's own name
    ({"password": "aaaaaaaaaaaa"}, "password"),
    ({"password": "x" * 129}, "password"),
    ({"display_name": "   "}, "display_name"),
    ({"display_name": "n" * 61}, "display_name"),
    ({"display_name": "bad\u0000name"}, "display_name"),
])
def test_invalid_registration_reports_the_field(browser, engine, payload, field):
    data = {"email": unique_email(), "password": PASSWORD, "display_name": "Valid Name", **payload}
    r = browser().post("/api/auth/register", json=data)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert field in _errors_by_field(r.json())
    if "@" in data["email"]:
        assert _user_row(engine, data["email"].strip().lower()) is None
    assert "mystery_session" not in r.headers.get("set-cookie", "")


def test_password_equal_to_email_is_rejected(browser):
    email = unique_email()
    r = browser().post("/api/auth/register", json={"email": email, "password": email, "display_name": "X"})
    assert r.status_code == 422 and "password" in _errors_by_field(r.json())


@pytest.mark.parametrize("body", [
    {"email": "a@b.test", "password": PASSWORD},                      # missing field
    {"email": "a@b.test", "password": PASSWORD, "display_name": "x", "is_admin": True},  # extra field
    {"email": ["a@b.test"], "password": PASSWORD, "display_name": "x"},  # wrong type
    {"email": "a@b.test", "password": "p" * 2000, "display_name": "x"},  # far too long
])
def test_malformed_registration_is_rejected_safely(browser, body):
    r = browser().post("/api/auth/register", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_malformed_json_is_rejected(browser):
    r = browser().post("/api/auth/register", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_duplicate_email_is_refused_without_creating_a_second_account(browser, engine):
    email = unique_email()
    register(browser(), email)
    r = browser().post("/api/auth/register",
                       json={"email": f" {email.upper()}", "password": "another password 9", "display_name": "Y"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_unavailable"
    assert "mystery_session" not in r.headers.get("set-cookie", "")
    with Session(engine) as s:
        assert s.scalar(text("SELECT count(*) FROM users WHERE email = :e"), {"e": email}) == 1


# ------------------------------------------------------------- password hashing


def test_password_hashing_and_verification():
    h = security.hash_password("a fine password")
    assert h.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert security.hash_password("a fine password") != h  # salted
    assert security.verify_password(h, "a fine password")
    assert not security.verify_password(h, "a fine passworD")
    assert not security.verify_password(None, "anything")  # unknown account: dummy work, never true
    assert not security.verify_password("not-a-hash", "anything")
    assert not security.needs_rehash(h)
    assert security.needs_rehash("$argon2id$v=19$m=8,t=1,p=1$c29tZXNhbHQ$aGFzaGhhc2hoYXNoaGFzaA")


# ----------------------------------------------------------------- sign in/out


def test_sign_in_issues_a_fresh_session_and_revokes_the_old_one(browser, engine):
    c = browser()
    acct = register(c)
    first = cookie_value(c)
    r = c.post("/api/auth/login", json={"email": acct.email.upper(), "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["id"] == acct.user["id"]
    second = cookie_value(c)
    assert second and second != first
    assert r.json()["csrf_token"] != acct.csrf
    sessions = _sessions(engine, acct.user["id"])
    by_hash = {s.token_hash: s for s in sessions}
    # Rotated: the old session is revoked (and cleaned up, so it may be gone entirely).
    old = by_hash.get(security.token_hash(first))
    assert old is None or old.revoked_at is not None
    assert by_hash[security.token_hash(second)].revoked_at is None
    assert sum(1 for s in sessions if s.revoked_at is None) == 1
    # The old cookie value no longer authenticates anyone.
    other = browser()
    other.cookies.set("mystery_session", first, path="/api")
    assert other.get("/api/auth/me").status_code == 401


def test_wrong_password_and_unknown_account_look_identical(browser):
    acct = register(browser())
    wrong = browser().post("/api/auth/login", json={"email": acct.email, "password": "wrong password 1"})
    unknown = browser().post("/api/auth/login", json={"email": unique_email(), "password": "wrong password 1"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "invalid_credentials"
    assert "mystery_session" not in wrong.headers.get("set-cookie", "")


def test_session_state_and_current_user(browser):
    c = browser()
    assert c.get("/api/auth/session").json() == {"authenticated": False, "user": None, "csrf_token": None,
                                                   "expires_at": None}
    assert c.get("/api/auth/me").status_code == 401
    assert c.get("/api/auth/me").json()["error"]["code"] == "not_authenticated"
    acct = register(c)
    state = c.get("/api/auth/session")
    assert state.headers["cache-control"] == "no-store"
    body = state.json()
    assert body["authenticated"] is True and body["user"]["id"] == acct.user["id"]
    assert body["csrf_token"] == acct.csrf  # stable for the session
    assert body["expires_at"]


def test_expired_session_is_rejected_and_its_cookie_cleared(browser, engine):
    c = browser()
    acct = register(c)
    with engine.begin() as conn:
        conn.execute(update(UserSession).where(UserSession.user_id == acct.user["id"])
                     .values(expires_at=security.now() - timedelta(seconds=1)))
    assert c.get("/api/auth/me").status_code == 401
    r = c.get("/api/auth/session")
    assert r.json()["authenticated"] is False
    assert 'mystery_session=""' in r.headers["set-cookie"] or "Max-Age=0" in r.headers["set-cookie"]


def test_session_lifetime_follows_settings(browser, engine):
    acct = register(browser())
    s = _sessions(engine, acct.user["id"])[0]
    assert timedelta(hours=335) < s.expires_at - s.created_at <= timedelta(hours=336)


@pytest.mark.parametrize("value", ["", "short", "x" * 300, "not valid chars !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!",
                                   "A" * 43])
def test_malformed_or_unknown_session_cookies_are_anonymous(browser, value):
    c = browser()
    c.cookies.set("mystery_session", value, path="/api")
    assert c.get("/api/auth/session").json()["authenticated"] is False
    assert c.get("/api/me/progress").status_code == 401


def test_sign_out_revokes_the_session_on_the_server(browser, engine):
    c = browser()
    acct = register(c)
    token = cookie_value(c)
    assert c.post("/api/auth/logout").status_code == 403  # signed in, but no CSRF token
    r = c.post("/api/auth/logout", headers=acct.h)
    assert r.status_code == 204
    assert "mystery_session" in r.headers["set-cookie"]
    row = next(s for s in _sessions(engine, acct.user["id"]) if s.token_hash == security.token_hash(token))
    assert row.revoked_at is not None
    replay = browser()
    replay.cookies.set("mystery_session", token, path="/api")  # a copy of the cookie is useless now
    assert replay.get("/api/auth/me").status_code == 401
    assert replay.get("/api/me/progress").status_code == 401
    # Signing out when already signed out is harmless.
    assert browser().post("/api/auth/logout").status_code == 204


def test_disabled_accounts_cannot_sign_in_and_lose_their_sessions(browser, engine):
    c = browser()
    acct = register(c)
    with engine.begin() as conn:
        conn.execute(update(User).where(User.id == acct.user["id"]).values(status="disabled"))
    assert c.get("/api/auth/me").status_code == 401
    r = browser().post("/api/auth/login", json={"email": acct.email, "password": PASSWORD})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"


# ----------------------------------------------------------------- CSRF / origin


def test_state_changing_requests_need_the_csrf_token(browser):
    c = browser()
    acct = register(c)
    assert c.patch("/api/account", json={"display_name": "New"}).status_code == 403
    r = c.patch("/api/account", json={"display_name": "New"}, headers={"X-CSRF-Token": "0" * 64})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf_failed"
    other = register(browser())  # another session's token does not work either
    assert c.patch("/api/account", json={"display_name": "New"}, headers=other.h).status_code == 403
    assert c.patch("/api/account", json={"display_name": "New"}, headers=acct.h).status_code == 200
    # Reads do not need it.
    assert c.get("/api/account").status_code == 200


def test_requests_from_other_sites_are_refused(browser):
    c = browser()
    acct = register(c)
    evil = {"Origin": "https://evil.example"}
    r = c.post("/api/auth/login", json={"email": acct.email, "password": PASSWORD}, headers=evil)
    assert r.status_code == 403 and r.json()["error"]["code"] == "origin_not_allowed"
    assert c.patch("/api/account", json={"display_name": "X"}, headers={**acct.h, **evil}).status_code == 403
    r = c.post("/api/arena/puzzles/garden-party/check", json={"version": 1, "assignment": {}}, headers=evil)
    assert r.status_code == 403
    # The configured frontend origin and the server's own origin are fine.
    ok = c.patch("/api/account", json={"display_name": "X"}, headers={**acct.h, "Origin": "http://localhost:5173"})
    assert ok.status_code == 200
    assert c.patch("/api/account", json={"display_name": "Y"},
                   headers={**acct.h, "Origin": "http://testserver"}).status_code == 200


def test_cors_allows_credentials_only_for_listed_origins(browser):
    c = browser()
    pre = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,x-csrf-token"}
    ok = c.options("/api/auth/login", headers={"Origin": "http://localhost:5173", **pre})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert ok.headers["access-control-allow-credentials"] == "true"
    assert "x-csrf-token" in ok.headers["access-control-allow-headers"].lower()
    bad = c.options("/api/auth/login", headers={"Origin": "https://evil.example", **pre})
    assert "access-control-allow-origin" not in bad.headers


# ------------------------------------------------------------------- settings


def test_profile_view_and_display_name_change(browser, engine):
    c = browser()
    acct = register(c, name="Old Name")
    assert c.get("/api/account").json()["display_name"] == "Old Name"
    r = c.patch("/api/account", json={"display_name": "  New   Name "}, headers=acct.h)
    assert r.status_code == 200 and r.json()["display_name"] == "New Name"
    bad = c.patch("/api/account", json={"display_name": ""}, headers=acct.h)
    assert bad.status_code == 422 and "display_name" in _errors_by_field(bad.json())
    # Email, id, and password hash cannot be changed through the profile.
    for extra in ({"email": "x@y.test"}, {"id": "abc"}, {"password_hash": "x"}):
        assert c.patch("/api/account", json={"display_name": "Z", **extra}, headers=acct.h).status_code == 422
    assert _user_row(engine, acct.email).display_name == "New Name"
    assert browser().patch("/api/account", json={"display_name": "Nope"}).status_code == 401


def test_password_change_rotates_the_session_and_signs_out_other_devices(browser, engine):
    laptop = browser()
    acct = register(laptop)
    phone = acct.sign_in_again(browser())
    old_cookie = cookie_value(laptop)

    wrong = laptop.post("/api/account/password", json={"current_password": "not it at all",
                                                       "new_password": "brand new password 7"}, headers=acct.h)
    assert wrong.status_code == 422 and "current_password" in _errors_by_field(wrong.json())
    weak = laptop.post("/api/account/password", json={"current_password": PASSWORD, "new_password": "short"},
                       headers=acct.h)
    assert weak.status_code == 422 and "new_password" in _errors_by_field(weak.json())
    same = laptop.post("/api/account/password", json={"current_password": PASSWORD, "new_password": PASSWORD},
                       headers=acct.h)
    assert same.status_code == 422

    r = laptop.post("/api/account/password", json={"current_password": PASSWORD,
                                                   "new_password": "brand new password 7"}, headers=acct.h)
    assert r.status_code == 200
    assert "password" not in r.text.lower().replace("password_", "")  # no hash or password echoed
    assert cookie_value(laptop) != old_cookie
    acct.update(r.json())
    assert laptop.get("/api/auth/me").status_code == 200       # this browser stays signed in
    assert phone.client.get("/api/auth/me").status_code == 401  # every other session ended
    assert browser().post("/api/auth/login", json={"email": acct.email, "password": PASSWORD}).status_code == 401
    assert browser().post("/api/auth/login",
                          json={"email": acct.email, "password": "brand new password 7"}).status_code == 200
    assert _user_row(engine, acct.email).password_hash.startswith("$argon2id$")


def test_sign_out_other_devices(browser):
    a = register(browser())
    b = a.sign_in_again(browser())
    c = a.sign_in_again(browser())
    r = a.client.post("/api/account/sessions/revoke-others", headers=a.h)
    assert r.json() == {"revoked": 2}
    assert a.client.get("/api/auth/me").status_code == 200
    assert b.client.get("/api/auth/me").status_code == 401 and c.client.get("/api/auth/me").status_code == 401


def test_credentials_never_reach_the_logs(browser, caplog):
    caplog.set_level(logging.DEBUG)
    c = browser()
    acct = register(c, password="log probe password 42")
    c.post("/api/auth/login", json={"email": acct.email, "password": "wrong probe password 9"})
    c.post("/api/auth/login", json={"email": acct.email, "password": "log probe password 42"})
    logged = caplog.text
    for secret in ("log probe password 42", "wrong probe password 9", cookie_value(c)):
        assert secret not in logged
