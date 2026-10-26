from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class AppInfo(BaseModel):
    name: str
    version: str
    environment: str


class DatabaseHealth(BaseModel):
    status: Literal["ok", "unavailable"]
    latency_ms: float | None = None
    # Current Alembic revision, or None if migrations have not been applied.
    migration_revision: str | None = None
    detail: str | None = None


class Features(BaseModel):
    # Optional features switched on for this deployment (LAB_ENABLED), so the
    # frontend can hide what the API would refuse.
    lab: bool
    # True when the Lab is on and only signed-in accounts may use it (production).
    lab_requires_account: bool


class HealthResponse(BaseModel):
    # "ok": app and database are both working.
    # "degraded": the app is running but the database is not reachable.
    status: Literal["ok", "degraded"]
    app: AppInfo
    database: DatabaseHealth
    features: Features
    checked_at: datetime
