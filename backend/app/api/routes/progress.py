"""Saved progress for the signed-in player (``/api/me``).

Every endpoint works only on the caller's own records: the user comes from
the session, and the puzzle or case from its public slug.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import CurrentUser, DbSession, no_store
from app.schemas.arena import ErrorResponse
from app.schemas.progress import (
    ArenaProgressOut,
    CaseProgressOut,
    Dashboard,
    RestartProgress,
    SaveArenaProgress,
    SaveCaseProgress,
)
from app.services import progress

router = APIRouter(prefix="/me", tags=["progress"], dependencies=[Depends(no_store)])

SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]
Version = Annotated[int, Query(ge=1, description="The published version the client has open.")]

_errors = {
    401: {"model": ErrorResponse, "description": "Not signed in"},
    403: {"model": ErrorResponse, "description": "Missing CSRF token"},
    404: {"model": ErrorResponse, "description": "No published puzzle or case with this slug"},
    409: {"model": ErrorResponse, "description": "Stale revision, or the puzzle/case was updated (version_mismatch)"},
    422: {"model": ErrorResponse, "description": "State refers to things not in this version, or is malformed"},
}


@router.get("/progress", response_model=Dashboard, responses={401: _errors[401]}, summary="Your saved progress")
def dashboard(user: CurrentUser, db: DbSession) -> Dashboard:
    """Your Arena puzzles and cases, most recently played first (up to 100 of each)."""
    return progress.dashboard(db, user)


@router.get("/arena/{slug}/progress", response_model=ArenaProgressOut, responses=_errors,
            summary="Your progress on an Arena puzzle")
def get_arena(slug: SlugPath, version: Version, user: CurrentUser, db: DbSession) -> ArenaProgressOut:
    """Revision 0 and an empty state mean nothing is saved for this version yet."""
    return progress.get_arena(db, user, slug, version)


@router.put("/arena/{slug}/progress", response_model=ArenaProgressOut, responses=_errors,
            summary="Save your grid marks and notes")
def save_arena(slug: SlugPath, body: SaveArenaProgress, user: CurrentUser, db: DbSession) -> ArenaProgressOut:
    """`revision` must equal the saved revision (409 `stale_revision` otherwise)."""
    return progress.save_arena(db, user, slug, body)


@router.post("/arena/{slug}/progress/restart", response_model=ArenaProgressOut, responses=_errors,
             summary="Restart an Arena puzzle (keeps notes)")
def restart_arena(slug: SlugPath, body: RestartProgress, user: CurrentUser, db: DbSession) -> ArenaProgressOut:
    return progress.restart_arena(db, user, slug, body)


@router.get("/cases/{slug}/progress", response_model=CaseProgressOut, responses=_errors,
            summary="Your progress on a case")
def get_case(slug: SlugPath, version: Version, user: CurrentUser, db: DbSession) -> CaseProgressOut:
    return progress.get_case(db, user, slug, version)


@router.put("/cases/{slug}/progress", response_model=CaseProgressOut, responses=_errors,
            summary="Save your notes, working theory, and evidence links")
def save_case(slug: SlugPath, body: SaveCaseProgress, user: CurrentUser, db: DbSession) -> CaseProgressOut:
    return progress.save_case(db, user, slug, body)


@router.post("/cases/{slug}/progress/restart", response_model=CaseProgressOut, responses=_errors,
             summary="Restart a case (keeps notes)")
def restart_case(slug: SlugPath, body: RestartProgress, user: CurrentUser, db: DbSession) -> CaseProgressOut:
    return progress.restart_case(db, user, slug, body)
