"""Fixtures for Arena tests.

Database tests use only the disposable *_test database (see tests/conftest.py,
which refuses any other name). The schema is migrated once for this package
and removed afterwards; each module starts from freshly seeded puzzles.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.puzzle import Puzzle, PuzzleVersion
from app.db.session import create_session_factory
from app.seed import seed_cases, seed_puzzles
from app.services.arena import clear_hint_cache
from tests.conftest import TEST_DATABASE_URL, make_settings

BACKEND_DIR = Path(__file__).resolve().parents[2]
ARENA_TABLES = ("arena_progress, case_progress, lab_drafts, user_sessions, auth_rate_limits, users, "
                "case_versions, cases, puzzle_attempts, puzzle_versions, puzzles")


def _alembic(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    cfg.attributes["database_url"] = url
    return cfg


@pytest.fixture(scope="package")
def db_url():
    if not TEST_DATABASE_URL:
        pytest.skip("no test database configured (TEST_DATABASE_URL or TEST_DB_NAME)")
    cfg = _alembic(TEST_DATABASE_URL)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield TEST_DATABASE_URL
    command.downgrade(cfg, "base")


@pytest.fixture(scope="package")
def engine(db_url):
    eng = create_engine(db_url)
    yield eng
    eng.dispose()


def reset_and_seed(engine) -> None:
    """Empty the Arena and case tables and seed the standard content.

    Seeds through the application's own session factory (autoflush off), the
    same configuration ``python -m app.seed`` uses.
    """
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {ARENA_TABLES} RESTART IDENTITY CASCADE"))
    with create_session_factory(engine)() as session:
        seed_puzzles(session)
        seed_cases(session)
        session.commit()
    clear_hint_cache()


@pytest.fixture(scope="module")
def seeded(engine):
    reset_and_seed(engine)
    return engine


@pytest.fixture
def fresh(engine):
    """Function-scoped: freshly seeded tables for tests that modify puzzles."""
    reset_and_seed(engine)
    return engine


@pytest.fixture(scope="module")
def client(seeded, db_url):
    app = create_app(make_settings(database_url=db_url))
    with TestClient(app) as c:
        yield c


def solution_of(engine, slug: str) -> dict[str, str]:
    """Read the private stored solution (tests only), without anchor rows."""
    with Session(engine) as s:
        puzzle = s.scalars(select(Puzzle).where(Puzzle.slug == slug)).one()
        version = s.scalars(select(PuzzleVersion).where(
            PuzzleVersion.puzzle_id == puzzle.id, PuzzleVersion.version == puzzle.published_version)).one()
        anchor = version.definition["categories"][0]["entities"]
        anchors = {e["id"] for e in anchor}
        return {k: v for k, v in version.solution.items() if k not in anchors}


def attempt_count(engine) -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM puzzle_attempts")).scalar_one()
