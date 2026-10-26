from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.db.session import get_engine
from app.main import create_app
from tests.conftest import make_settings


def _sqlite_engine(revision: str | None):
    """A real in-memory engine standing in for PostgreSQL in unit tests."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    if revision is not None:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32))"))
            conn.execute(text("INSERT INTO alembic_version VALUES (:r)"), {"r": revision})
    return engine


def _client_with_engine(engine, **settings) -> TestClient:
    app = create_app(make_settings(**settings))
    app.dependency_overrides[get_engine] = lambda: engine
    return TestClient(app)


def test_health_ok_when_database_connected():
    with _client_with_engine(_sqlite_engine("0001")) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == {"name": "Mystery Engine", "version": "0.1.0", "environment": "test"}
    assert body["database"]["status"] == "ok"
    assert body["database"]["migration_revision"] == "0001"
    assert body["database"]["latency_ms"] >= 0
    assert body["database"]["detail"] is None
    assert "checked_at" in body


def test_health_reports_lab_off_in_production_by_default():
    with _client_with_engine(_sqlite_engine("0005"), app_env="production", cors_origins="https://x.test") as client:
        body = client.get("/api/health").json()
    assert body["features"] == {"lab": False, "lab_requires_account": False}


def test_health_reports_lab_on_when_enabled():
    settings = {"app_env": "production", "cors_origins": "https://x.test", "lab_enabled": True}
    with _client_with_engine(_sqlite_engine("0005"), **settings) as client:
        assert client.get("/api/health").json()["features"] == {"lab": True, "lab_requires_account": True}
    with _client_with_engine(_sqlite_engine("0005")) as client:  # development/test default: on
        assert client.get("/api/health").json()["features"] == {"lab": True, "lab_requires_account": False}


def test_health_reports_missing_migrations():
    with _client_with_engine(_sqlite_engine(None)) as client:
        body = client.get("/api/health").json()

    assert body["status"] == "ok"
    assert body["database"]["migration_revision"] is None
    assert "no migrations" in body["database"]["detail"]


def test_health_returns_503_when_database_unreachable(unreachable_db_client):
    response = unreachable_db_client.get("/api/health")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == {
        "status": "unavailable",
        "latency_ms": None,
        "migration_revision": None,
        "detail": "The database could not be reached.",
    }
    assert body["features"] == {"lab": True, "lab_requires_account": False}  # still reported while the database is down


def test_unhealthy_response_does_not_leak_connection_details(unreachable_db_client):
    text_body = unreachable_db_client.get("/api/health").text
    for secret in ("not-a-real-password", "tester", "127.0.0.1", "mystery_engine_test"):
        assert secret not in text_body
