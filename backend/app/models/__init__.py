"""Import every model here so Base.metadata (and Alembic) can see it."""

from app.models.app_metadata import AppMetadata

__all__ = ["AppMetadata"]
