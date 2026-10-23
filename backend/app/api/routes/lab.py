"""Mystery Lab endpoints (author-only).

Two ways to reach a draft:

* Signed in: drafts you create belong to your account. They are reachable
  only through your session (state-changing requests also need the CSRF
  token); nobody else can open them, whatever id or key they send.
* Anonymous (and Phase 5 drafts): each draft has a random edit key, returned
  once when the draft is created and sent as the ``X-Lab-Token`` header.
  A signed-in author can claim such a draft into their account with its key;
  the key then stops working.

The whole Lab returns 404 when LAB_ENABLED is off (the default in production).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, LabUser, no_store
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


router = APIRouter(prefix="/lab", tags=["lab"], dependencies=[Depends(require_lab), Depends(no_store)])

DbSession = Annotated[Session, Depends(get_db)]
DraftId = Annotated[str, Path(pattern=r"^[0-9a-f\-]{36}$", description="Draft id (UUID)")]
Token = Annotated[str | None, Header(alias="X-Lab-Token", max_length=100, description="The draft's edit key")]
SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]

_errors = {
    403: {"model": ErrorResponse, "description": "Signed in, but the CSRF token is missing"},
    404: {"model": ErrorResponse, "description": "Unknown draft, not yours, wrong edit key, or Lab disabled"},
    409: {"model": ErrorResponse, "description": "Stale revision"},
    422: {"model": ErrorResponse, "description": "Invalid content, or publishing refused"},
}


def _uid(user) -> str | None:
    return user.id if user is not None else None


@router.get("/drafts", response_model=LookupResponse, responses={401: {"model": ErrorResponse}},
            summary="Your account's drafts")
def my_drafts(user: CurrentUser, db: DbSession) -> LookupResponse:
    """Drafts owned by the signed-in account, newest first. Never anyone else's."""
    return LookupResponse(items=lab.list_owned(db, user.id))


@router.post("/drafts", response_model=DraftCreated, status_code=status.HTTP_201_CREATED, responses=_errors,
             summary="Create a draft")
def create_draft(body: CreateRequest, db: DbSession, user: LabUser) -> DraftCreated:
    """Create a draft (from the built-in template when `content` is omitted). Signed in: it belongs to
    your account and `token` is null. Anonymous: the edit key in `token` is shown only once."""
    draft, token = lab.create_draft(db, body.content, owner_id=_uid(user))
    return DraftCreated(draft=lab.to_out(db, draft), token=token)


@router.post("/drafts/lookup", response_model=LookupResponse, summary="Summaries of keyed drafts this browser holds")
def lookup(body: LookupRequest, db: DbSession) -> LookupResponse:
    """Unknown ids, wrong keys, and drafts that belong to an account are skipped silently."""
    return LookupResponse(items=lab.lookup(db, body.drafts))


@router.get("/drafts/{draft_id}", response_model=DraftOut, responses=_errors, summary="Open a draft")
def get_draft(draft_id: DraftId, db: DbSession, user: LabUser, token: Token = None) -> DraftOut:
    return lab.get_draft(db, draft_id, token, _uid(user))


@router.put("/drafts/{draft_id}", response_model=DraftOut, responses=_errors, summary="Save a draft")
def update_draft(draft_id: DraftId, body: UpdateRequest, db: DbSession, user: LabUser,
                 token: Token = None) -> DraftOut:
    """Save new content. `revision` must match the stored revision (409 otherwise)."""
    return lab.update_draft(db, draft_id, token, body.revision, body.content, _uid(user))


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_errors,
               summary="Discard a draft")
def delete_draft(draft_id: DraftId, db: DbSession, user: LabUser, token: Token = None) -> Response:
    """Deletes the draft only. Anything already published is unaffected."""
    lab.delete_draft(db, draft_id, token, _uid(user))
    return Response(status_code=status.HTTP_204_NO_CONTENT, headers={"Cache-Control": "no-store"})


@router.post("/drafts/{draft_id}/claim", response_model=DraftOut,
             responses={**_errors, 401: {"model": ErrorResponse}}, summary="Move a keyed draft into your account")
def claim(draft_id: DraftId, db: DbSession, user: CurrentUser, token: Token = None) -> DraftOut:
    """Needs the draft's edit key (`X-Lab-Token`). Atomic; afterwards the key no longer opens the draft.
    A draft that already belongs to an account cannot be claimed (404, like an unknown draft)."""
    return lab.claim(db, draft_id, token, user.id)


@router.post("/drafts/{draft_id}/validate", response_model=ValidationReport, responses=_errors,
             summary="Validate with the real solver")
def validate(draft_id: DraftId, db: DbSession, user: LabUser, token: Token = None) -> ValidationReport:
    """Definition problems, solver status (INCONSISTENT / UNIQUE / MULTIPLE / UNVERIFIED), search
    statistics, and publication blockers. Author-only: for a UNIQUE puzzle it includes the solution."""
    return lab.validate_draft(db, draft_id, token, user_id=_uid(user))


@router.get("/drafts/{draft_id}/preview", response_model=PuzzleDetail, responses=_errors,
            summary="Preview as the Arena would show it")
def preview(draft_id: DraftId, db: DbSession, user: LabUser, token: Token = None) -> PuzzleDetail:
    """The public Arena puzzle model built from the draft. Nothing is published."""
    return lab.preview(db, draft_id, token, _uid(user))


@router.post("/drafts/{draft_id}/publish", response_model=PublishResponse, responses=_errors,
             summary="Publish to the Arena")
def publish(draft_id: DraftId, body: PublishRequest, db: DbSession, user: LabUser,
            token: Token = None) -> PublishResponse:
    """Re-validates on the server and publishes only a proven-UNIQUE puzzle, as a new version."""
    return lab.publish(db, draft_id, token, body.revision, _uid(user))


@router.post("/drafts/from-puzzle/{slug}", response_model=DraftCreated, status_code=status.HTTP_201_CREATED,
             responses=_errors, summary="Edit a published Arena puzzle as a new draft")
def from_puzzle(slug: SlugPath, db: DbSession, user: LabUser) -> DraftCreated:
    """Copies the published version into a new draft. The published version is never modified."""
    draft, token = lab.from_published(db, slug, owner_id=_uid(user))
    return DraftCreated(draft=lab.to_out(db, draft), token=token)


@router.post("/generate", response_model=GenerateResponse, status_code=status.HTTP_201_CREATED,
             responses=_errors, summary="Generate a candidate puzzle as a draft")
def generate(body: GenerateRequest, db: DbSession, user: LabUser) -> GenerateResponse:
    """Builds a proven-unique puzzle from a planted answer and removes unnecessary clues, re-checking
    uniqueness after every removal. The result is a draft; it is not published."""
    content, report = lab_generator.generate(body)
    draft, token = lab.create_draft(db, content, origin="generated", owner_id=_uid(user))
    return GenerateResponse(draft=lab.to_out(db, draft), token=token, report=report)
