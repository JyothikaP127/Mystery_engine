from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


def test_routes_are_registered():
    app = create_app(make_settings())
    paths = app.openapi()["paths"]
    assert "get" in paths["/api/health"]
    with TestClient(app) as client:
        assert client.get("/api/docs").status_code == 200


def test_docs_are_disabled_in_production():
    app = create_app(make_settings(app_env="production", cors_origins="https://example.com"))
    with TestClient(app) as client:
        assert client.get("/api/docs").status_code == 404
        assert client.get("/api/openapi.json").status_code == 404


def test_unknown_route_returns_json_error_shape():
    with TestClient(create_app(make_settings())) as client:
        response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_unexpected_errors_do_not_leak_details():
    app = create_app(make_settings())

    @app.get("/api/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/boom")

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    assert "secret internal detail" not in response.text


def test_cors_allows_configured_origin_only():
    app = create_app(make_settings(cors_origins="http://localhost:5173"))
    with TestClient(app) as client:
        allowed = client.options(
            "/api/health",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
        )
        denied = client.options(
            "/api/health",
            headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "GET"},
        )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in denied.headers
