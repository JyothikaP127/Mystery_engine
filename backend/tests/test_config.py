import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.config import Settings
from tests.conftest import make_settings


def test_url_is_built_from_parts_with_special_characters_escaped():
    password = "p@ss:w/rd#%?"
    settings = make_settings(db_password=password, db_port=5433)

    url = settings.sqlalchemy_url
    rendered = url.render_as_string(hide_password=False)

    assert url.drivername == "postgresql+psycopg"
    assert password not in rendered  # escaped, not inserted raw
    parsed = make_url(rendered)
    assert parsed.password == password
    assert (parsed.host, parsed.port, parsed.database) == ("127.0.0.1", 5433, "mystery_engine_test")


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_database_url_is_normalised_to_psycopg(scheme):
    settings = Settings(
        _env_file=None,
        database_url=f"{scheme}://u:secret@db.example.com/app?sslmode=require",
    )
    url = settings.sqlalchemy_url
    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "require"


def test_database_url_takes_priority_over_parts():
    settings = make_settings(database_url="postgresql://u:p@other-host/otherdb")
    assert settings.sqlalchemy_url.host == "other-host"


def test_non_postgres_database_url_is_rejected():
    settings = Settings(_env_file=None, database_url="sqlite:///local.db")
    with pytest.raises(ValueError, match="PostgreSQL"):
        _ = settings.sqlalchemy_url


def test_missing_database_settings_fail_with_a_helpful_message():
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)
    message = str(excinfo.value)
    assert "DATABASE_URL" in message
    assert "DB_HOST" in message and "DB_NAME" in message and "DB_USER" in message


def test_blank_values_count_as_missing():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="   ")


def test_settings_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("DB_HOST", "envhost")
    monkeypatch.setenv("DB_NAME", "envdb")
    monkeypatch.setenv("DB_USER", "envuser")
    monkeypatch.setenv("DB_PASSWORD", "envpass")
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")

    settings = Settings(_env_file=None)

    assert settings.sqlalchemy_url.host == "envhost"
    assert settings.cors_origin_list == ["http://a.test", "http://b.test"]


def test_invalid_values_are_rejected():
    with pytest.raises(ValidationError):
        make_settings(app_env="staging")
    with pytest.raises(ValidationError):
        make_settings(db_port=70000)


def test_wildcard_cors_is_rejected_in_production():
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        make_settings(app_env="production", cors_origins="*")


def test_password_is_hidden_in_repr_and_safe_label():
    settings = make_settings(db_password="super-secret-value")
    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in settings.safe_database_label
    assert "super-secret-value" not in str(settings.sqlalchemy_url)


# ------------------------------------------------------------ sessions (Phase 6)


def test_wildcard_cors_is_rejected_everywhere_with_cookie_sessions():
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        make_settings(app_env="development", cors_origins="http://localhost:5173,*")


def test_session_cookie_defaults_follow_the_environment():
    dev = make_settings(app_env="development")
    assert dev.cookie_secure is False and dev.session_cookie_samesite == "lax"
    assert dev.session_ttl_hours == 336 and dev.session_cookie_name == "mystery_session"
    assert make_settings(app_env="production", cors_origins="https://example.org").cookie_secure is True
    assert make_settings(app_env="development", session_cookie_secure=True).cookie_secure is True


def test_production_refuses_insecure_session_cookies():
    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE"):
        make_settings(app_env="production", cors_origins="https://example.org", session_cookie_secure=False)


def test_samesite_none_requires_a_secure_cookie():
    with pytest.raises(ValueError, match="SAMESITE"):
        make_settings(app_env="development", session_cookie_samesite="none")
    assert make_settings(app_env="development", session_cookie_samesite="none",
                         session_cookie_secure=True).cookie_secure


@pytest.mark.parametrize("field, value", [("session_ttl_hours", 0), ("session_cookie_name", "bad name;"),
                                          ("auth_max_failures_per_account", 0)])
def test_session_settings_are_bounded(field, value):
    with pytest.raises(ValueError):
        make_settings(**{field: value})


# ------------------------------------------------------- production (Phase 7)


def test_production_requires_explicit_https_origins():
    """Regression: production used to fall back to the development origin http://localhost:5173."""
    with pytest.raises(ValueError, match="CORS_ORIGINS explicitly"):
        make_settings(app_env="production")
    for bad in ("http://example.org", "https://example.org,http://localhost:5173", " , "):
        with pytest.raises(ValueError, match="https://"):
            make_settings(app_env="production", cors_origins=bad)
    ok = make_settings(app_env="production", cors_origins="https://example.org, https://www.example.org")
    assert ok.cors_origin_list == ["https://example.org", "https://www.example.org"]
    assert ok.cookie_secure and not ok.lab_active


def test_development_defaults_stay_convenient():
    dev = make_settings(app_env="development")
    assert dev.cors_origin_list == ["http://localhost:5173"] and dev.lab_active and not dev.cookie_secure


def test_password_hashing_is_capped_in_parallel(monkeypatch):
    """At most MAX_CONCURRENT_HASHES Argon2 computations run at once (memory bound)."""
    import threading
    import time

    from app.core import security

    active = peak = 0
    lock = threading.Lock()

    class SlowHasher:
        def verify(self, stored, password):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return True

    monkeypatch.setattr(security, "_hasher", SlowHasher())
    threads = [threading.Thread(target=security.verify_password, args=("h", "p")) for _ in range(16)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert 1 <= peak <= security.MAX_CONCURRENT_HASHES
