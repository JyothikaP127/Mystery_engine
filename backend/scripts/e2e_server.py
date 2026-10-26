"""Start the application for end-to-end tests, on the disposable test database.

Started by Playwright (frontend/playwright.config.ts). It:

1. resolves the test database exactly like the backend tests do
   (TEST_DATABASE_URL, or TEST_DB_NAME in backend/.env) and refuses any
   database whose name does not end in "_test";
2. migrates it and EMPTIES every application table (test data only);
3. runs the production start path (scripts/start.py: migrate, seed, serve)
   in production mode: Secure cookies, strict origins, security headers,
   and the built frontend served from the same origin. The Lab is enabled
   deliberately (LAB_ENABLED=true) because the journeys cover it;
4. inserts the legacy keyed drafts named in E2E_LEGACY_DRAFTS (made by
   e2e/global-setup.ts with random keys), because the production Lab no
   longer lets anyone create keyed drafts, but accounts can still claim old ones.

Never point this at a database you care about; the name check is the guard.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND_DIST = BACKEND.parent / "frontend" / "dist"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)


def main() -> None:
    from tests.conftest import TEST_DATABASE_URL  # resolves and enforces the *_test name

    if not TEST_DATABASE_URL:
        raise SystemExit("No test database configured: set TEST_DATABASE_URL, or TEST_DB_NAME in backend/.env.")
    if not (FRONTEND_DIST / "index.html").is_file():
        raise SystemExit("frontend/dist is missing: run `npm run build` in frontend/ first.")

    port = os.environ.get("E2E_PORT", "8123")
    os.environ.update({
        "DATABASE_URL": TEST_DATABASE_URL,
        "APP_ENV": "production",
        "CORS_ORIGINS": "https://e2e.invalid",  # required in production; the app is same-origin anyway
        "LAB_ENABLED": "true",
        "FRONTEND_DIST": str(FRONTEND_DIST),
        "HOST": "127.0.0.1",
        "PORT": port,
        "LOG_LEVEL": "WARNING",
        # Many test accounts come from one address; sign-in failure limits keep their defaults.
        "AUTH_MAX_REGISTRATIONS_PER_CLIENT": "500",
        "AUTH_MAX_REGISTRATIONS_TOTAL": "5000",
    })

    import start  # scripts/start.py

    start.migrate()
    reset_test_data(TEST_DATABASE_URL)
    insert_legacy_drafts(TEST_DATABASE_URL, os.environ.get("E2E_LEGACY_DRAFTS"))
    start.main()


def reset_test_data(url: str) -> None:
    from sqlalchemy import create_engine, text

    import app.models  # noqa: F401  (registers every table)
    from app.db.base import Base

    tables = [t.name for t in Base.metadata.sorted_tables if t.name != "app_metadata"]
    engine = create_engine(url)
    with engine.begin() as conn:
        assert conn.execute(text("SELECT current_database()")).scalar_one().endswith("_test")
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    engine.dispose()


def insert_legacy_drafts(url: str, spec: str | None) -> None:
    import json

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.models.lab import LabDraft
    from app.services import lab

    if not spec:
        return
    engine = create_engine(url)
    with Session(engine) as session:
        for draft in json.loads(spec).values():
            content = lab.template()
            session.add(LabDraft(id=draft["id"], token_hash=lab._hash(draft["token"]), owner_id=None, revision=1,
                                 title=content.title, origin="blank", content=lab._dump(content)))
        session.commit()
    engine.dispose()


if __name__ == "__main__":
    sys.path.insert(0, str(BACKEND / "scripts"))
    main()
