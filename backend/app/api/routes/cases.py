"""Detective Mysteries endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import Player
from app.db.session import get_db
from app.schemas.arena import CheckRequest, ErrorResponse, HintRequest
from app.schemas.cases import AccuseResponse, CaseDetail, CaseHintResponse, CaseList
from app.services import cases, progress

router = APIRouter(prefix="/cases", tags=["cases"])

SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80,
                               description="Case slug, e.g. wexcombe-sapphire")]
DbSession = Annotated[Session, Depends(get_db)]

_errors = {
    404: {"model": ErrorResponse, "description": "No published case with this slug"},
    409: {"model": ErrorResponse, "description": "The case changed since the client loaded it"},
    422: {"model": ErrorResponse, "description": "Malformed, incomplete, or invalid input"},
}


@router.get("", response_model=CaseList, summary="List published detective cases")
def list_cases(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> CaseList:
    """Published, solver-verified cases, easiest first. No answers are included."""
    return cases.list_cases(db, limit, offset)


@router.get("/{slug}", response_model=CaseDetail, responses={404: _errors[404]}, summary="Open a case")
def get_case(slug: SlugPath, db: DbSession) -> CaseDetail:
    """The full case file: briefing, suspects, evidence, timeline, relationships, and the
    accusation form's structure. Never includes the solution or the epilogue."""
    return cases.public_detail(cases.load_case(db, slug))


@router.post("/{slug}/accuse", response_model=AccuseResponse, responses=_errors, summary="Make an accusation")
def accuse(slug: SlugPath, body: CheckRequest, db: DbSession, user: Player) -> AccuseResponse:
    """Submit a complete account (`assignment`: every non-suspect entity -> suspect).

    Checked on the server with the solver's independent verifier. A wrong
    account reveals only how many evidence items contradict it; the culprit
    and epilogue are returned only for a correct account.
    """
    return cases.accuse(db, slug, body, record=progress.case_recorders(db, user)[0])


@router.post("/{slug}/hint", response_model=CaseHintResponse, responses=_errors,
             summary="Get the next fact the evidence proves")
def get_hint(slug: SlugPath, body: HintRequest, db: DbSession, user: Player) -> CaseHintResponse:
    """One forced solver deduction (never a guess), linked to the evidence behind it.
    `placed` is the player's working theory; `ruled_out` lists pairs already excluded."""
    return cases.get_hint(db, slug, body, record=progress.case_recorders(db, user)[1])
