"""Migration and model wiring.

The first group runs anywhere. The second group (marked ``integration``)
needs a real, disposable PostgreSQL database given by TEST_DATABASE_URL.
"""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from alembic import command
from app.db.base import Base
from app.main import create_app
from app.models import AppMetadata
from tests.conftest import TEST_DATABASE_URL, make_settings, requires_postgres

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _alembic_config(database_url: str | None = None) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["configure_logger"] = False
    if database_url:
        config.attributes["database_url"] = database_url
    return config


def _head() -> str:
    """The latest migration revision (what "upgrade head" applies)."""
    return ScriptDirectory.from_config(_alembic_config()).get_current_head()


def test_models_are_registered_on_metadata():
    assert "app_metadata" in Base.metadata.tables
    assert AppMetadata.__table__.c.key.primary_key


def test_migration_history_is_linear_with_single_head():
    script = ScriptDirectory.from_config(_alembic_config())
    heads = script.get_heads()
    assert len(heads) == 1, f"migration history has branched: {heads}"
    revisions = list(script.walk_revisions())
    # Every revision has at most one parent, and walking down from the head
    # reaches the root through every migration file.
    assert all(not isinstance(r.down_revision, (tuple, list)) for r in revisions)
    chain, current = [], heads[0]
    while current is not None:
        chain.append(current)
        current = script.get_revision(current).down_revision
    files = list((BACKEND_DIR / "alembic" / "versions").glob("*.py"))
    assert len(chain) == len(revisions) == len(files)
    assert revisions[-1].down_revision is None


def test_offline_sql_generation(capsys):
    """Render the migration as SQL without a database (alembic upgrade --sql)."""
    config = _alembic_config("postgresql+psycopg://u:p@localhost/x")
    command.upgrade(config, "head", sql=True)
    sql = capsys.readouterr().out
    assert "CREATE TABLE app_metadata" in sql
    assert "schema_marker" in sql


# ---------------------------------------------------------------- integration


@pytest.fixture
def migrated_database():
    """Upgrade the disposable test database to head, then downgrade it again."""
    config = _alembic_config(TEST_DATABASE_URL)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield TEST_DATABASE_URL
    command.downgrade(config, "base")


@requires_postgres
@pytest.mark.integration
def test_fresh_database_migrates_and_matches_models(migrated_database):
    # alembic check fails if the models and migrations have drifted apart.
    command.check(_alembic_config(migrated_database))

    engine = create_engine(migrated_database)
    with Session(engine) as session:
        marker = session.scalars(
            select(AppMetadata).where(AppMetadata.key == "schema_marker")
        ).one()
        version = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    engine.dispose()

    assert marker.value == "mystery-engine-phase-1"
    assert marker.updated_at is not None
    assert version == _head()


@requires_postgres
@pytest.mark.integration
def test_health_against_real_postgres(migrated_database):
    app = create_app(make_settings(database_url=migrated_database))
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["migration_revision"] == _head()
