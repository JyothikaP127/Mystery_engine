import os

import pytest
from fastapi.testclient import TestClient
from dotenv import dotenv_values
from sqlalchemy.engine import URL, make_url

from app.core.config import ENV_FILE, Settings
from app.main import create_app

SETTINGS_ENV_VARS = [
    "APP_ENV", "LOG_LEVEL", "CORS_ORIGINS", "DATABASE_URL", "LAB_ENABLED",
    "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_CONNECT_TIMEOUT",
    "SESSION_COOKIE_NAME", "SESSION_TTL_HOURS", "SESSION_COOKIE_SECURE", "SESSION_COOKIE_SAMESITE",
    "AUTH_WINDOW_MINUTES", "AUTH_MAX_FAILURES_PER_ACCOUNT", "AUTH_MAX_FAILURES_PER_CLIENT", "AUTH_MAX_REGISTRATIONS_TOTAL",
    "AUTH_MAX_REGISTRATIONS_PER_CLIENT", "FRONTEND_DIST",
]


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    """Keep tests independent of the developer's shell and backend/.env."""
    for name in SETTINGS_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def make_settings(**overrides) -> Settings:
    """Settings that never read backend/.env."""
    values = {
        "app_env": "test",
        # Generous, so the many accounts the suite registers never share-limit
        # each other; tests/accounts/test_limits_and_deletion.py tests the cap.
        "auth_max_registrations_total": 1000000,
        "db_host": "127.0.0.1",
        "db_name": "mystery_engine_test",
        "db_user": "tester",
        "db_password": "not-a-real-password",
        "db_connect_timeout": 1,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture
def unreachable_db_client():
    """An app whose database points at a closed port, so connections fail fast."""
    app = create_app(make_settings(db_port=1))
    with TestClient(app) as client:
        yield client


# Real-PostgreSQL integration tests run only when a disposable test database
# is configured, either as TEST_DATABASE_URL (CI) or as TEST_DB_NAME in
# backend/.env (local; reuses DB_HOST/DB_PORT/DB_USER/DB_PASSWORD).
def _resolve_test_database_url() -> str | None:
    file_values = dotenv_values(ENV_FILE) if ENV_FILE.exists() else {}
    raw = os.environ.get("TEST_DATABASE_URL") or file_values.get("TEST_DATABASE_URL")
    if raw:
        url = make_url(raw)
    elif file_values.get("TEST_DB_NAME"):
        password = file_values.get("DB_PASSWORD") or None
        url = URL.create(
            "postgresql",
            username=file_values.get("DB_USER"),
            password=password,
            host=file_values.get("DB_HOST", "localhost"),
            port=int(file_values.get("DB_PORT") or 5432),
            database=file_values["TEST_DB_NAME"],
        )
    else:
        return None
    # These tests drop every table, so only ever run them on a *_test database.
    if not (url.database or "").endswith("_test"):
        raise RuntimeError(
            f"Refusing to run integration tests on database {url.database!r}: "
            "its name must end with '_test'."
        )
    return url.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


TEST_DATABASE_URL = _resolve_test_database_url()

requires_postgres = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="no test database configured (TEST_DATABASE_URL or TEST_DB_NAME)"
)
