"""Import every model here so Base.metadata (and Alembic) can see it."""

from app.models.app_metadata import AppMetadata
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion

__all__ = ["AppMetadata", "Puzzle", "PuzzleAttempt", "PuzzleVersion"]
