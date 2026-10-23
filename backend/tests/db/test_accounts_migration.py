"""Migration 0005 against a database that already holds Phase 5 data."""

import hashlib

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.main import create_app
from app.services.lab import _dump, template
from tests.conftest import make_settings, requires_postgres
from tests.db.test_migrations import _alembic_config, migrated_database  # noqa: F401  (fixture)

pytestmark = [pytest.mark.integration, requires_postgres]

LEGACY_ID = "11111111-2222-4333-8444-555555555555"
LEGACY_KEY = "legacy-edit-key-from-phase-5-xxxxxxxxxxxxxxx"


def test_phase5_drafts_survive_the_upgrade_and_keep_working(migrated_database):
    cfg = _alembic_config(migrated_database)
    command.downgrade(cfg, "0004")
    engine = create_engine(migrated_database)
    import json
    content = json.dumps(_dump(template()))
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO lab_drafts (id, token_hash, title, content) "
                          "VALUES (:id, :h, 'Legacy draft', CAST(:c AS jsonb))"),
                     {"id": LEGACY_ID, "h": hashlib.sha256(LEGACY_KEY.encode()).hexdigest(), "c": content})
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT token_hash, owner_id, revision, title FROM lab_drafts WHERE id = :id"),
                           {"id": LEGACY_ID}).one()
    assert row.owner_id is None and row.revision == 1 and row.title == "Legacy draft"
    assert row.token_hash == hashlib.sha256(LEGACY_KEY.encode()).hexdigest()  # untouched

    app = create_app(make_settings(database_url=migrated_database))
    with TestClient(app) as c:
        r = c.get(f"/api/lab/drafts/{LEGACY_ID}", headers={"X-Lab-Token": LEGACY_KEY})
        assert r.status_code == 200 and r.json()["access"] == "edit_key"
        assert c.get(f"/api/lab/drafts/{LEGACY_ID}", headers={"X-Lab-Token": "wrong"}).status_code == 404

    # Downgrading keeps keyed drafts and removes only account-owned ones (no key could open them).
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, email, password_hash, display_name) "
                          "VALUES ('u1', 'u1@example.test', 'x', 'U')"))
        conn.execute(text("INSERT INTO lab_drafts (id, owner_id, title, content) "
                          "VALUES ('22222222-2222-4333-8444-555555555555', 'u1', 'Owned', CAST(:c AS jsonb))"),
                     {"c": content})
    command.downgrade(cfg, "0004")
    with engine.connect() as conn:
        ids = [r[0] for r in conn.execute(text("SELECT id FROM lab_drafts"))]
    assert ids == [LEGACY_ID]
    engine.dispose()
