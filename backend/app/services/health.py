import logging
import time

from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.schemas.health import DatabaseHealth

logger = logging.getLogger(__name__)

UNAVAILABLE_MESSAGE = "The database could not be reached."


def check_database(engine: Engine) -> DatabaseHealth:
    """Open a real connection, run a query, and read the migration revision.

    Errors are logged on the server; the public result only carries a generic
    message so connection details never leak to clients.
    """
    started = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1")).scalar_one()
            revision = None
            if inspect(conn).has_table("alembic_version"):
                revision = conn.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one_or_none()
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        logger.debug("Database health check error detail", exc_info=True)
        return DatabaseHealth(status="unavailable", detail=UNAVAILABLE_MESSAGE)

    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    detail = None if revision else "Connected, but no migrations have been applied."
    return DatabaseHealth(
        status="ok",
        latency_ms=latency_ms,
        migration_revision=revision,
        detail=detail,
    )
