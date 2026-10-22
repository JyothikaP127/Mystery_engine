"""Mystery Lab endpoints (author-only).

There are no user accounts yet. Each draft has a random edit key, returned
once when the draft is created and required as the ``X-Lab-Token`` header for
every operation on it. The whole Lab returns 404 when LAB_ENABLED is off
(the default in production).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request, Response, status
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.session import get_db
from app.schemas.arena import ErrorResponse, PuzzleDetail
from app.schemas.lab import (
    CreateRequest,
    DraftCreated,
    DraftOut,
    GenerateRequest,
    GenerateResponse,
    LookupRequest,
    LookupResponse,
    PublishRequest,
    PublishResponse,
    UpdateRequest,
    ValidationReport,
)
from app.services import lab, lab_generator


def require_lab(request: Request) -> None:
    if not request.app.state.settings.lab_active:
        raise AppError(404, "not_found", "Not Found")


router = APIRouter(prefix="/lab", tags=["lab"], dependencies=[Depends(require_lab)])

DbSession = Annotated[Session, Depends(get_db)]
DraftId = Annotated[str, Path(pattern=r"^[0-9a-f\-]{36}$", description="Draft id (UUID)")]
Token = Annotated[str | None, Header(alias="X-Lab-Token", max_length=100, description="The draft's edit key")]
SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]

_errors = {
    404: {"model": ErrorResponse, "description": "Unknown draft, wrong edit key, or Lab disabled"},
    409: {"model": ErrorResponse, "description": "Stale revision"},
    422: {"model": ErrorResponse, "description": "Invalid content, or publishing refused"},
}


@router.post("/drafts", response_model=DraftCreated, status_code=status.HTTP_201_CREATED, responses=_errors,
             summary="Create a draft")
def create_draft(body: CreateRequest, db: DbSession) -> DraftCreated:
    """Create a draft (from the built-in template when `content` is omitted). The edit key in the
    response is shown only once."""
    draft, token = lab.create_draft(db, body.content)
    return DraftCreated(draft=lab.to_out(db, draft), token=token)


@router.post("/drafts/lookup", response_model=LookupResponse, summary="Summaries of drafts this browser holds")
def lookup(body: LookupRequest, db: DbSession) -> LookupResponse:
    """Unknown ids and wrong keys are skipped silently."""
    return LookupResponse(items=lab.lookup(db, body.drafts))


@router.get("/drafts/{draft_id}", response_model=DraftOut, responses=_errors, summary="Open a draft")
def get_draft(draft_id: DraftId, db: DbSession, token: Token = None) -> DraftOut:
    return lab.get_draft(db, draft_id, token)


@router.put("/drafts/{draft_id}", response_model=DraftOut, responses=_errors, summary="Save a draft")
def update_draft(draft_id: DraftId, body: UpdateRequest, db: DbSession, token: Token = None) -> DraftOut:
    """Save new content. `revision` must match the stored revision (409 otherwise)."""
    return lab.update_draft(db, draft_id, token, body.revision, body.content)


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_errors,
               summary="Discard a draft")
def delete_draft(draft_id: DraftId, db: DbSession, token: Token = None) -> Response:
    """Deletes the draft only. Anything already published is unaffected."""
    lab.delete_draft(db, draft_id, token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/drafts/{draft_id}/validate", response_model=ValidationReport, responses=_errors,
             summary="Validate with the real solver")
def validate(draft_id: DraftId, db: DbSession, token: Token = None) -> ValidationReport:
    """Definition problems, solver status (INCONSISTENT / UNIQUE / MULTIPLE / UNVERIFIED), search
    statistics, and publication blockers. Author-only: for a UNIQUE puzzle it includes the solution."""
    return lab.validate_draft(db, draft_id, token)


@router.get("/drafts/{draft_id}/preview", response_model=PuzzleDetail, responses=_errors,
            summary="Preview as the Arena would show it")
def preview(draft_id: DraftId, db: DbSession, token: Token = None) -> PuzzleDetail:
    """The public Arena puzzle model built from the draft. Nothing is published."""
    return lab.preview(db, draft_id, token)


@router.post("/drafts/{draft_id}/publish", response_model=PublishResponse, responses=_errors,
             summary="Publish to the Arena")
def publish(draft_id: DraftId, body: PublishRequest, db: DbSession, token: Token = None) -> PublishResponse:
    """Re-validates on the server and publishes only a proven-UNIQUE puzzle, as a new version."""
    return lab.publish(db, draft_id, token, body.revision)


@router.post("/drafts/from-puzzle/{slug}", response_model=DraftCreated, status_code=status.HTTP_201_CREATED,
             responses=_errors, summary="Edit a published Arena puzzle as a new draft")
def from_puzzle(slug: SlugPath, db: DbSession) -> DraftCreated:
    """Copies the published version into a new draft. The published version is never modified."""
    draft, token = lab.from_published(db, slug)
    return DraftCreated(draft=lab.to_out(db, draft), token=token)


@router.post("/generate", response_model=GenerateResponse, status_code=status.HTTP_201_CREATED,
             responses=_errors, summary="Generate a candidate puzzle as a draft")
def generate(body: GenerateRequest, db: DbSession) -> GenerateResponse:
    """Builds a proven-unique puzzle from a planted answer and removes unnecessary clues, re-checking
    uniqueness after every removal. The result is a draft; it is not published."""
    content, report = lab_generator.generate(body)
    draft, token = lab.create_draft(db, content, origin="generated")
    return GenerateResponse(draft=lab.to_out(db, draft), token=token, report=report)
