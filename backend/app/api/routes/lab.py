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
When it is on in production (``Settings.lab_public``):

* every Lab endpoint needs a signed-in session (401 otherwise), so there is
  no anonymous way to create, edit, validate, or publish anything;
* edit keys open nothing: a legacy keyed draft can only be claimed into the
  signed-in account (``/claim`` with its key), then used as an account draft;
* only your own published puzzles can be copied or given new versions, and
  the per-account quotas in ``app/services/lab_limits.py`` apply.

Solver work is capped at a few concurrent runs in every environment.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import Auth, CurrentUser, LabUser, no_store
from app.core.config import Settings
from app.core.errors import AppError
from app.db.session import get_db
from app.schemas.arena import ErrorResponse, PuzzleDetail, PuzzleList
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
    UnpublishResponse,
    UpdateRequest,
    ValidationReport,
)
from app.services import lab, lab_generator, lab_limits


def require_lab(request: Request, auth: Auth) -> None:
    settings: Settings = request.app.state.settings
    if not settings.lab_active:
        raise AppError(404, "not_found", "Not Found")
    if settings.lab_public and auth.user is None:
        raise AppError(401, "not_authenticated", "Sign in to use the Mystery Lab.")


router = APIRouter(prefix="/lab", tags=["lab"], dependencies=[Depends(require_lab), Depends(no_store)])

DbSession = Annotated[Session, Depends(get_db)]
DraftId = Annotated[str, Path(pattern=r"^[0-9a-f\-]{36}$", description="Draft id (UUID)")]
KeyHeader = Annotated[str | None, Header(alias="X-Lab-Token", max_length=100, description="The draft's edit key")]


def draft_key(request: Request, key: KeyHeader = None) -> str | None:
    """The edit key, honoured outside production only. In production a keyed draft
    must be claimed into an account first; its key opens nothing else."""
    return None if request.app.state.settings.lab_public else key


Token = Annotated[str | None, Depends(draft_key)]
SlugPath = Annotated[str, Path(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)]

_errors = {
    403: {"model": ErrorResponse, "description": "Signed in, but the CSRF token is missing"},
    401: {"model": ErrorResponse, "description": "Production: sign in to use the Lab"},
    404: {"model": ErrorResponse, "description": "Unknown draft, not yours, wrong edit key, or Lab disabled"},
    409: {"model": ErrorResponse, "description": "Stale revision"},
    422: {"model": ErrorResponse, "description": "Invalid content, publishing refused, or draft limit reached"},
    429: {"model": ErrorResponse, "description": "Lab quota reached (production)"},
    503: {"model": ErrorResponse, "description": "The solver is busy; try again shortly"},
}


class Guard:
    """Production quotas for one request (no-ops outside production, where the
    caller is always signed in: see ``require_lab``)."""

    def __init__(self, request: Request, db: Session, user) -> None:
        settings: Settings = request.app.state.settings
        self.public = settings.lab_public
        self.db, self.user_id = db, _uid(user)

    def reserve(self, action: str) -> list[str]:
        return lab_limits.reserve(self.db, action, self.user_id) if self.public and self.user_id else []

    def release(self, buckets: list[str]) -> None:
        if buckets:
            lab_limits.release(self.db, buckets)

    def new_draft(self) -> None:
        if self.public:
            lab_limits.check_draft_capacity(self.db, self.user_id)
            self.reserve("create")


def _uid(user) -> str | None:
    return user.id if user is not None else None


@router.get("/drafts", response_model=LookupResponse, responses={401: {"model": ErrorResponse}},
            summary="Your account's drafts")
def my_drafts(user: CurrentUser, db: DbSession) -> LookupResponse:
    """Drafts owned by the signed-in account, newest first. Never anyone else's."""
    return LookupResponse(items=lab.list_owned(db, user.id))


@router.post("/drafts", response_model=DraftCreated, status_code=status.HTTP_201_CREATED, responses=_errors,
             summary="Create a draft")
def create_draft(body: CreateRequest, request: Request, db: DbSession, user: LabUser) -> DraftCreated:
    """Create a draft (from the built-in template when `content` is omitted). Signed in: it belongs to
    your account and `token` is null. Anonymous: the edit key in `token` is shown only once."""
    Guard(request, db, user).new_draft()
    draft, token = lab.create_draft(db, body.content, owner_id=_uid(user))
    return DraftCreated(draft=lab.to_out(db, draft), token=token)


@router.post("/drafts/lookup", response_model=LookupResponse, summary="Summaries of keyed drafts this browser holds")
def lookup(body: LookupRequest, db: DbSession) -> LookupResponse:
    """Unknown ids, wrong keys, and drafts that belong to an account are skipped silently."""
    return LookupResponse(items=lab.lookup(db, body.drafts))


@router.get("/drafts/{draft_id}", response_model=DraftOut, responses=_errors, summary="Open a draft")
def get_draft(draft_id: DraftId, db: DbSession, user: LabUser, token: Token) -> DraftOut:
    return lab.get_draft(db, draft_id, token, _uid(user))


@router.put("/drafts/{draft_id}", response_model=DraftOut, responses=_errors, summary="Save a draft")
def update_draft(draft_id: DraftId, body: UpdateRequest, db: DbSession, user: LabUser,
                 token: Token) -> DraftOut:
    """Save new content. `revision` must match the stored revision (409 otherwise)."""
    return lab.update_draft(db, draft_id, token, body.revision, body.content, _uid(user))


@router.delete("/drafts/{draft_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_errors,
               summary="Discard a draft")
def delete_draft(draft_id: DraftId, db: DbSession, user: LabUser, token: Token) -> Response:
    """Deletes the draft only. Anything already published is unaffected."""
    lab.delete_draft(db, draft_id, token, _uid(user))
    return Response(status_code=status.HTTP_204_NO_CONTENT, headers={"Cache-Control": "no-store"})


@router.post("/drafts/{draft_id}/claim", response_model=DraftOut,
             responses={**_errors, 401: {"model": ErrorResponse}}, summary="Move a keyed draft into your account")
def claim(draft_id: DraftId, request: Request, db: DbSession, user: CurrentUser, token: KeyHeader = None) -> DraftOut:
    """Needs the draft's edit key (`X-Lab-Token`). Atomic; afterwards the key no longer opens the draft.
    A draft that already belongs to an account cannot be claimed (404, like an unknown draft)."""
    if Guard(request, db, user).public:
        lab_limits.check_draft_capacity(db, user.id)
    return lab.claim(db, draft_id, token, user.id)


@router.post("/drafts/{draft_id}/validate", response_model=ValidationReport, responses=_errors,
             summary="Validate with the real solver")
def validate(draft_id: DraftId, request: Request, db: DbSession, user: LabUser,
             token: Token) -> ValidationReport:
    """Definition problems, solver status (INCONSISTENT / UNIQUE / MULTIPLE / UNVERIFIED), search
    statistics, and publication blockers. Author-only: for a UNIQUE puzzle it includes the solution."""
    guard = Guard(request, db, user)
    with lab_limits.solver_slot():
        guard.reserve("solve")
        return lab.validate_draft(db, draft_id, token, user_id=_uid(user), public=guard.public)


@router.get("/drafts/{draft_id}/preview", response_model=PuzzleDetail, responses=_errors,
            summary="Preview as the Arena would show it")
def preview(draft_id: DraftId, db: DbSession, user: LabUser, token: Token) -> PuzzleDetail:
    """The public Arena puzzle model built from the draft. Nothing is published."""
    return lab.preview(db, draft_id, token, _uid(user))


@router.post("/drafts/{draft_id}/publish", response_model=PublishResponse, responses=_errors,
             summary="Publish to the Arena")
def publish(draft_id: DraftId, body: PublishRequest, request: Request, db: DbSession, user: LabUser,
            token: Token) -> PublishResponse:
    """Re-validates on the server and publishes only a proven-UNIQUE puzzle, as a new version.
    In production this needs an account, and only that account's own puzzles get new versions."""
    guard = Guard(request, db, user)
    if guard.public and user is None:
        raise lab.sign_in_to_publish()
    with lab_limits.solver_slot():
        guard.reserve("solve")
        quota = guard.reserve("publish")
        try:
            return lab.publish(db, draft_id, token, body.revision, _uid(user), public=guard.public)
        except AppError:
            guard.release(quota)  # only publications that happen count toward the daily limit
            raise


@router.post("/published/{slug}/unpublish", response_model=UnpublishResponse,
             responses={**_errors, 401: {"model": ErrorResponse}}, summary="Unpublish one of your puzzles")
def unpublish(slug: SlugPath, db: DbSession, user: CurrentUser) -> UnpublishResponse:
    """Removes your own published Arena puzzle from every public API. Signed in, with the CSRF token;
    any puzzle that is not yours answers 404. Safe to repeat. Publish the draft again to restore it."""
    return lab.unpublish(db, slug, user.id)


@router.get("/editable-puzzles", response_model=PuzzleList, summary="Published puzzles you may open as a draft")
def editable_puzzles(request: Request, db: DbSession, user: LabUser) -> PuzzleList:
    """Every Arena puzzle outside production; in production only those published from your account."""
    items = lab.editable_puzzles(db, _uid(user), public=request.app.state.settings.lab_public)
    return PuzzleList(items=items, total=len(items), limit=50, offset=0)


@router.post("/drafts/from-puzzle/{slug}", response_model=DraftCreated, status_code=status.HTTP_201_CREATED,
             responses=_errors, summary="Edit a published Arena puzzle as a new draft")
def from_puzzle(slug: SlugPath, request: Request, db: DbSession, user: LabUser) -> DraftCreated:
    """Copies the published version into a new draft. The published version is never modified.
    In production only puzzles published from your own account can be copied."""
    guard = Guard(request, db, user)
    guard.new_draft()
    draft, token = lab.from_published(db, slug, owner_id=_uid(user), public=guard.public)
    return DraftCreated(draft=lab.to_out(db, draft), token=token)


@router.post("/generate", response_model=GenerateResponse, status_code=status.HTTP_201_CREATED,
             responses=_errors, summary="Generate a candidate puzzle as a draft")
def generate(body: GenerateRequest, request: Request, db: DbSession, user: LabUser) -> GenerateResponse:
    """Builds a proven-unique puzzle from a planted answer and removes unnecessary clues, re-checking
    uniqueness after every removal. The result is a draft; it is not published."""
    guard = Guard(request, db, user)
    with lab_limits.solver_slot():
        guard.new_draft()
        guard.reserve("generate")
        content, report = lab_generator.generate(body)
    draft, token = lab.create_draft(db, content, origin="generated", owner_id=_uid(user))
    return GenerateResponse(draft=lab.to_out(db, draft), token=token, report=report)
