"""Application settings, loaded from environment variables and backend/.env.

The database can be configured in one of two ways:

* ``DATABASE_URL`` - a full URL (typical for hosted databases such as Neon).
* ``DB_HOST`` / ``DB_PORT`` / ``DB_NAME`` / ``DB_USER`` / ``DB_PASSWORD`` -
  separate parts (typical for local development). The URL is built with
  SQLAlchemy's ``URL.create`` so special characters in passwords are escaped
  safely.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BACKEND_DIR / ".env"

DRIVER = "postgresql+psycopg"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Mystery Engine"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Comma-separated list in the environment, e.g. "http://localhost:5173".
    cors_origins: str = "http://localhost:5173"

    # Mystery Lab (puzzle authoring). Unset = enabled except in production;
    # set LAB_ENABLED=true/false to decide explicitly. Drafts made while signed
    # in belong to the account; anonymous drafts still use edit keys.
    lab_enabled: bool | None = None

    # Accounts and sessions. The session cookie holds a random id; only its
    # SHA-256 hash is stored. Secure defaults to on in production (HTTPS).
    session_cookie_name: str = Field(default="mystery_session", pattern=r"^[A-Za-z0-9_\-]{1,64}$")
    session_ttl_hours: int = Field(default=336, ge=1, le=2160)  # 14 days
    session_cookie_secure: bool | None = None
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Rate limits for sign-in, registration, and password-checked actions.
    # Counters live in PostgreSQL, so they hold across workers and restarts.
    auth_window_minutes: int = Field(default=15, ge=1, le=1440)
    auth_max_failures_per_account: int = Field(default=5, ge=1, le=1000)
    auth_max_failures_per_client: int = Field(default=30, ge=1, le=100000)
    auth_max_registrations_per_client: int = Field(default=10, ge=1, le=100000)
    # All clients together, per hour. Client addresses can be forged behind a
    # proxy (see docs/deployment.md), so this caps account creation however
    # many addresses an abuser claims to have.
    auth_max_registrations_total: int = Field(default=100, ge=1, le=1000000)

    # Optional: serve the built frontend (frontend/dist) from this app, so the
    # site and the API share one origin. Used by the production container.
    frontend_dist: str | None = None

    database_url: SecretStr | None = None
    db_host: str | None = None
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str | None = None
    db_user: str | None = None
    db_password: SecretStr | None = None
    # Seconds to wait when opening a database connection. Kept short so the
    # health check answers quickly when the database is down.
    db_connect_timeout: int = Field(default=3, ge=1, le=60)

    @field_validator("database_url", "db_password", mode="before")
    @classmethod
    def _blank_to_none(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _require_database_settings(self) -> "Settings":
        if self.database_url is None:
            missing = [
                name.upper()
                for name in ("db_host", "db_name", "db_user")
                if not getattr(self, name)
            ]
            if missing:
                raise ValueError(
                    "Database is not configured. Set DATABASE_URL, or set "
                    + ", ".join(missing)
                    + " (and DB_PASSWORD) in backend/.env."
                )
        if self.app_env == "production" and "*" in self.cors_origin_list:
            raise ValueError("CORS_ORIGINS must not contain '*' in production.")
        if self.app_env == "production":
            # The development default (http://localhost:5173) must never be
            # trusted in production: origins have to be configured explicitly.
            if "cors_origins" not in self.model_fields_set:
                raise ValueError("Set CORS_ORIGINS explicitly in production (the site's https:// origin).")
            insecure = [o for o in self.cors_origin_list if not o.startswith("https://")]
            if insecure or not self.cors_origin_list:
                raise ValueError("CORS_ORIGINS must list only https:// origins in production"
                                 + (f"; not {', '.join(insecure)}." if insecure else "."))
        if "*" in self.cors_origin_list:
            # Cookies are sent with API requests, so the browser must only
            # share responses with listed origins.
            raise ValueError("CORS_ORIGINS must list exact origins; '*' is not allowed with cookie sessions.")
        if self.app_env == "production" and self.session_cookie_secure is False:
            raise ValueError("SESSION_COOKIE_SECURE cannot be false in production (sessions require HTTPS).")
        if self.session_cookie_samesite == "none" and not self.cookie_secure:
            raise ValueError("SESSION_COOKIE_SAMESITE=none requires a Secure cookie (HTTPS).")
        return self

    @property
    def cookie_secure(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.app_env == "production"

    @property
    def lab_active(self) -> bool:
        return self.lab_enabled if self.lab_enabled is not None else self.app_env != "production"

    @property
    def lab_public(self) -> bool:
        """Production Lab rules: only accounts publish, only their own puzzles can
        be copied or given new versions, and quotas apply (app/services/lab_limits.py).
        Development and tests keep the open, trusted authoring of earlier phases."""
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sqlalchemy_url(self) -> URL:
        """The database URL as a SQLAlchemy ``URL`` object (password included)."""
        if self.database_url is not None:
            url = make_url(self.database_url.get_secret_value())
            if url.get_backend_name() not in ("postgresql", "postgres"):
                raise ValueError("DATABASE_URL must point to a PostgreSQL database.")
            # Hosted providers hand out postgres:// or postgresql:// URLs;
            # force the psycopg 3 driver.
            return url.set(drivername=DRIVER)
        return URL.create(
            drivername=DRIVER,
            username=self.db_user,
            password=self.db_password.get_secret_value() if self.db_password else None,
            host=self.db_host,
            port=self.db_port,
            database=self.db_name,
        )

    @property
    def safe_database_label(self) -> str:
        """Host/database description that is safe to log (no credentials)."""
        url = self.sqlalchemy_url
        return f"{url.host}:{url.port or 5432}/{url.database}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
