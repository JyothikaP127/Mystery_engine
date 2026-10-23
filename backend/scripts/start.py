"""Production start-up: validate settings, migrate, seed, then serve.

Used by the container (Dockerfile) and by the end-to-end tests, so the path
that is tested is the path that is deployed. Run from backend/:

    python scripts/start.py

Configuration comes from environment variables (see docs/deployment.md).
Steps:

1. Load and validate settings. Production refuses insecure values (no
   explicit https:// CORS_ORIGINS, a non-Secure session cookie, ...), so a
   misconfigured service fails at start instead of running unsafely.
2. ``alembic upgrade head`` (forward only; never downgrades).
3. ``python -m app.seed`` (idempotent; publishes built-in content only if
   the solver proves it UNIQUE).
4. uvicorn, with proxy headers trusted only from FORWARDED_ALLOW_IPS.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

logger = logging.getLogger("start")


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")


def seed() -> None:
    from app.seed import main as seed_main

    if seed_main() != 0:
        raise SystemExit("Seeding failed; not starting.")


def serve() -> None:
    import uvicorn

    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8000")),
        # Trust X-Forwarded-* only from the reverse proxy (see docs/deployment.md).
        proxy_headers=True,
        forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1"),
        workers=int(os.environ.get("WEB_CONCURRENCY", "1")),
        server_header=False,
        log_level=os.environ.get("LOG_LEVEL", "info").lower(),
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    from app.core.config import get_settings

    settings = get_settings()  # raises with a clear message on unsafe or missing settings
    logger.info("Starting %s (%s), database %s, Lab %s", settings.app_name, settings.app_env,
                settings.safe_database_label, "on" if settings.lab_active else "off")
    if os.environ.get("SKIP_MIGRATIONS") != "1":
        migrate()
    if os.environ.get("SKIP_SEED") != "1":
        seed()
    serve()


if __name__ == "__main__":
    main()
