"""Deployment shape: security headers and serving the built frontend (no database needed)."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings


@pytest.fixture
def dist(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>EnigmaVerse</title>", encoding="utf-8")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "manifest.webmanifest").write_text('{"name": "EnigmaVerse"}', encoding="utf-8")
    (tmp_path / "icon-192.png").write_bytes(b"png")
    (tmp_path.parent / "secret.txt").write_text("outside dist", encoding="utf-8")
    return tmp_path


def test_security_headers_on_api_and_error_responses():
    with TestClient(create_app(make_settings())) as c:
        for r in (c.get("/api/auth/session"), c.get("/api/nope"), c.post("/api/auth/login", content=b"x" * 70_000)):
            assert r.headers["x-content-type-options"] == "nosniff"
            assert r.headers["x-frame-options"] == "DENY"
            assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
            assert "strict-transport-security" not in r.headers  # not outside production


def test_hsts_only_in_production():
    app = create_app(make_settings(app_env="production", cors_origins="https://example.org"))
    with TestClient(app, base_url="https://testserver") as c:
        assert c.get("/api/auth/session").headers["strict-transport-security"].startswith("max-age=31536000")


def test_serves_the_built_frontend_on_one_origin(dist):
    with TestClient(create_app(make_settings(frontend_dist=str(dist)))) as c:
        home = c.get("/")
        assert home.status_code == 200 and "EnigmaVerse" in home.text
        assert home.headers["cache-control"] == "no-cache"
        deep = c.get("/arena/garden-party")  # client-side route survives a reload
        assert deep.status_code == 200 and deep.text == home.text
        asset = c.get("/assets/index-abc123.js")
        assert asset.status_code == 200 and "immutable" in asset.headers["cache-control"]
        # Regression: with nosniff, a script served as text/plain never runs (seen on Windows).
        assert asset.headers["content-type"].startswith("text/javascript")
        assert c.get("/favicon.svg").headers["content-type"].startswith("image/svg+xml")
        assert c.get("/favicon.svg").text == "<svg/>"
        manifest = c.get("/manifest.webmanifest")
        assert manifest.headers["content-type"].startswith("application/manifest+json")
        assert manifest.json()["name"] == "EnigmaVerse"
        assert c.get("/icon-192.png").headers["content-type"] == "image/png"
        assert c.get("/api/auth/session").json()["authenticated"] is False  # the API still wins
        unknown = c.get("/api/no-such-thing")
        assert unknown.status_code == 404 and unknown.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("path", ["/..%2Fsecret.txt", "/%2e%2e/secret.txt", "/assets/..%2F..%2Fsecret.txt"])
def test_no_path_traversal_out_of_the_frontend_directory(dist, path):
    with TestClient(create_app(make_settings(frontend_dist=str(dist)))) as c:
        r = c.get(path)
        assert "outside dist" not in r.text


def test_missing_build_is_a_clear_startup_error(tmp_path):
    with pytest.raises(RuntimeError, match="npm run build"):
        create_app(make_settings(frontend_dist=str(tmp_path)))
