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
