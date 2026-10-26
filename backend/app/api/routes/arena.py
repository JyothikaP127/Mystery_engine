"""Logic Puzzle Arena endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import Player, revalidate
from app.db.session import get_db
from app.schemas.arena import (
    CheckRequest,
    CheckResponse,
    ErrorResponse,
    HintRequest,
    HintResponse,
    PuzzleDetail,
    PuzzleList,
)
from app.services import arena, progress

router = APIRouter(prefix="/arena", tags=["arena"], dependencies=[Depends(revalidate)])

SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80,
                               description="Puzzle slug, e.g. garden-party")]
DbSession = Annotated[Session, Depends(get_db)]

_errors = {
    404: {"model": ErrorResponse, "description": "No published puzzle with this slug"},
    409: {"model": ErrorResponse, "description": "The puzzle changed since the client loaded it"},
    422: {"model": ErrorResponse, "description": "Malformed, incomplete, or invalid input"},
}


@router.get("/puzzles", response_model=PuzzleList, summary="List published puzzles")
def list_puzzles(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> PuzzleList:
    """Published, solver-verified puzzles, easiest first. No answers are included."""
    return arena.list_puzzles(db, limit, offset)


@router.get("/puzzles/{slug}", response_model=PuzzleDetail, responses={404: _errors[404]},
            summary="Get a puzzle to play")
def get_puzzle(slug: SlugPath, db: DbSession) -> PuzzleDetail:
    """Everything needed to draw the grid and clues. Never includes the solution."""
    return arena.public_detail(arena.load_published(db, slug))


@router.post("/puzzles/{slug}/check", response_model=CheckResponse, responses=_errors,
             summary="Check a completed grid")
def check_answer(slug: SlugPath, body: CheckRequest, db: DbSession, user: Player) -> CheckResponse:
    """Verify a complete assignment on the server.

    Returns 200 with `correct` true/false for a well-formed, complete grid
    (only the number of broken clues is revealed), or 422 if the submission
    is malformed or incomplete. Each check is recorded anonymously; for a signed-in
    player (with a valid CSRF token) the result is also saved to their progress.
    """
    return arena.check_answer(db, slug, body, record=progress.arena_recorders(db, user)[0])


@router.post("/puzzles/{slug}/hint", response_model=HintResponse, responses=_errors,
             summary="Get the next justified deduction")
def get_hint(slug: SlugPath, body: HintRequest, db: DbSession, user: Player) -> HintResponse:
    """Return one deduction the solver proved from the clues alone (never a guess),
    skipping what the player has already marked. If a mark contradicts a proven
    deduction, that deduction is returned with status `conflict`."""
    return arena.get_hint(db, slug, body, record=progress.arena_recorders(db, user)[1])
