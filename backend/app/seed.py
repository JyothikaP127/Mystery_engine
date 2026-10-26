"""Seed (or update) the Arena puzzles and the detective cases.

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
from app.content.detective_cases import DETECTIVE_CASES
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import create_db_engine, create_session_factory
from app.services.case_publishing import CaseContent, upsert_and_publish_case
from app.services.publishing import PublishError, PuzzleContent, upsert_and_publish

logger = logging.getLogger("app.seed")


def seed_puzzles(session: Session, puzzles: tuple[PuzzleContent, ...] = ARENA_PUZZLES) -> dict[str, str]:
    """Upsert and publish every puzzle. The caller commits or rolls back."""
    return {content.slug: upsert_and_publish(session, content, keep_unpublished=True) for content in puzzles}


def seed_cases(session: Session, cases: tuple[CaseContent, ...] = DETECTIVE_CASES) -> dict[str, str]:
    """Upsert and publish every detective case. The caller commits or rolls back."""
    return {content.slug: upsert_and_publish_case(session, content) for content in cases}


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings)
    try:
        with create_session_factory(engine)() as session:
            try:
                outcomes = seed_puzzles(session)
                outcomes.update({f"case:{slug}": result for slug, result in seed_cases(session).items()})
                session.commit()
            except PublishError as exc:
                session.rollback()
                logger.error("Seeding aborted, nothing was written: %s", exc)
                return 1
    finally:
        engine.dispose()
    for slug, outcome in outcomes.items():
        print(f"{slug:<28} {outcome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
