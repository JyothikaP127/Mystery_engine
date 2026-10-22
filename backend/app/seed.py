"""Seed (or update) the Arena puzzles.

Run from backend/:  .\\.venv\\Scripts\\python -m app.seed

Safe to repeat: unchanged puzzles are left alone, changed content becomes a
new version, nothing is deleted, and attempt records are never touched. The
whole run is one transaction: if any puzzle fails validation or is not proven
UNIQUE, nothing is written.
"""

from __future__ import annotations

import logging
import sys

from sqlalchemy.orm import Session

from app.content.arena_puzzles import ARENA_PUZZLES
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import create_db_engine, create_session_factory
from app.services.publishing import PublishError, PuzzleContent, upsert_and_publish

logger = logging.getLogger("app.seed")


def seed_puzzles(session: Session, puzzles: tuple[PuzzleContent, ...] = ARENA_PUZZLES) -> dict[str, str]:
    """Upsert and publish every puzzle. The caller commits or rolls back."""
    return {content.slug: upsert_and_publish(session, content) for content in puzzles}


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings)
    try:
        with create_session_factory(engine)() as session:
            try:
                outcomes = seed_puzzles(session)
                session.commit()
            except PublishError as exc:
                session.rollback()
                logger.error("Seeding aborted, nothing was written: %s", exc)
                return 1
    finally:
        engine.dispose()
    for slug, outcome in outcomes.items():
        print(f"{slug:<20} {outcome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
