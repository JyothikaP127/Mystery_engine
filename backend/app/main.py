"""FastAPI application factory.

Run locally with:  uvicorn app.main:create_app --factory --reload
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.headers import SecurityHeadersMiddleware
from app.core.limits import BodySizeLimitMiddleware
from app.core.origin import OriginCheckMiddleware
from app.core.spa import mount_frontend
from app.core.logging import configure_logging
from app.db.session import create_db_engine, create_session_factory

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting %s (%s), database %s",
            settings.app_name,
            settings.app_env,
            settings.safe_database_label,
        )
        yield
        app.state.engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        # Interactive API docs are handy locally but not needed in production.
        docs_url=None if settings.app_env == "production" else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.app_env == "production" else "/api/openapi.json",
    )

    app.state.settings = settings
    app.state.engine = create_db_engine(settings)
    app.state.session_factory = create_session_factory(app.state.engine)

    # Arena requests are small; 64 KiB is far above any legitimate body.
    # Added before CORS so CORS (outermost) also covers its 413 responses.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=64 * 1024)
    # Refuse writes sent by pages on unlisted sites (CSRF defence in depth).
    app.add_middleware(OriginCheckMiddleware, allowed_origins=settings.cors_origin_list)
    # Credentials are allowed because sessions use a cookie; origins are an
    # exact list (Settings rejects "*").
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-Lab-Token", "X-CSRF-Token"],
    )
    # Outermost: every response, including errors and 413s, gets the headers.
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.app_env == "production")
    register_error_handlers(app)
    app.include_router(api_router)
    if settings.frontend_dist:
        mount_frontend(app, settings.frontend_dist)  # after the API, so /api routes win
    return app
