from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import Engine

from app.core.config import Settings
from app.db.session import get_engine
from app.schemas.health import AppInfo, Features, HealthResponse
from app.services.health import check_database

router = APIRouter(tags=["health"])


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check the API and its database connection",
    responses={503: {"model": HealthResponse, "description": "Database unavailable"}},
)
def health(
    response: Response,
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthResponse:
    database = check_database(engine)
    healthy = database.status == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    response.headers["Cache-Control"] = "no-store"
    return HealthResponse(
        status="ok" if healthy else "degraded",
        app=AppInfo(
            name=settings.app_name,
            version=settings.app_version,
            environment=settings.app_env,
        ),
        database=database,
        features=Features(lab=settings.lab_active, lab_requires_account=settings.lab_active and settings.lab_public),
        checked_at=datetime.now(UTC),
    )
