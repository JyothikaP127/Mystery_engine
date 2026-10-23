"""Fixtures for accounts, sessions, saved progress, and Lab ownership.

Reuses the Arena database fixtures (disposable *_test database only). Each
TestClient has its own cookie jar, so separate clients act as separate
browsers or devices against the same server.
"""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.arena.conftest import client, db_url, engine, fresh, seeded, solution_of  # noqa: F401
from tests.conftest import make_settings

PASSWORD = "correct horse battery"

# Generous limits so ordinary tests never trip rate limiting; the rate-limit
# tests build their own app with small limits.
RELAXED = dict(auth_max_failures_per_account=1000, auth_max_failures_per_client=100000,
               auth_max_registrations_per_client=100000)


@pytest.fixture(scope="module")
def app(seeded, db_url):
    return create_app(make_settings(database_url=db_url, **RELAXED))


@pytest.fixture
def browser(app):
    """Factory for independent browsers (separate cookie jars) on one server."""
    opened = []

    def make() -> TestClient:
        c = TestClient(app)
        c.__enter__()
        opened.append(c)
        return c

    yield make
    for c in opened:
        c.__exit__(None, None, None)


def unique_email(prefix: str = "player") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.test"


class Account:
    """A signed-in browser: its client, CSRF token, and user."""

    def __init__(self, client: TestClient, body: dict, email: str, password: str):
        self.client = client
        self.email = email
        self.password = password
        self.update(body)

    def update(self, body: dict) -> None:
        self.user = body["user"]
        self.csrf = body["csrf_token"]

    @property
    def h(self) -> dict:
        return {"X-CSRF-Token": self.csrf}

    def sign_in_again(self, client: TestClient) -> "Account":
        r = client.post("/api/auth/login", json={"email": self.email, "password": self.password})
        assert r.status_code == 200, r.text
        return Account(client, r.json(), self.email, self.password)


def register(client: TestClient, email: str | None = None, password: str = PASSWORD,
             name: str = "Test Player") -> Account:
    email = email or unique_email()
    r = client.post("/api/auth/register", json={"email": email, "password": password, "display_name": name})
    assert r.status_code == 201, r.text
    return Account(client, r.json(), email.strip().lower(), password)


def cookie_value(client: TestClient, name: str = "mystery_session") -> str | None:
    for c in client.cookies.jar:
        if c.name == name:
            return c.value
    return None
