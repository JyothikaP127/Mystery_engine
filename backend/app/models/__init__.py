"""Import every model here so Base.metadata (and Alembic) can see it."""

from app.models.app_metadata import AppMetadata
from app.models.case import Case, CaseVersion
from app.models.lab import LabDraft
from app.models.progress import ArenaProgress, CaseProgress
from app.models.puzzle import Puzzle, PuzzleAttempt, PuzzleVersion
from app.models.user import AuthRateLimit, User, UserSession

__all__ = [
    "AppMetadata", "ArenaProgress", "AuthRateLimit", "Case", "CaseProgress", "CaseVersion", "LabDraft", "Puzzle",
    "PuzzleAttempt", "PuzzleVersion", "User", "UserSession",
]
