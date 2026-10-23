"""Account settings for the signed-in user. There is no way to name another account."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import Auth, CurrentUser, DbSession, clear_session_cookie, no_store, settings_of
from app.api.routes.auth import _errors, signed_in, user_out
from app.schemas.auth import AccountDeletion, PasswordChange, ProfileUpdate, RevokeResult, SessionState, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/account", tags=["account"], dependencies=[Depends(no_store)])


@router.get("", response_model=UserOut, responses={401: _errors[401]}, summary="Your profile")
def profile(user: CurrentUser) -> UserOut:
    return user_out(user)


@router.patch("", response_model=UserOut, responses=_errors, summary="Change your display name")
def update_profile(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> UserOut:
    return user_out(auth_service.update_profile(db, user, body.display_name))


@router.post("/password", response_model=SessionState, responses=_errors, summary="Change your password")
def change_password(body: PasswordChange, user: CurrentUser, request: Request, response: Response,
                    db: DbSession) -> SessionState:
    """Needs the current password. Signs out every other device; this browser gets a new session
    (and a new CSRF token)."""
    issued = auth_service.change_password(db, settings_of(request), user, current_password=body.current_password,
                                          new_password=body.new_password)
    return signed_in(response, request, user, issued)


@router.post("/sessions/revoke-others", response_model=RevokeResult, responses=_errors,
             summary="Sign out every other device")
def revoke_others(user: CurrentUser, auth: Auth, db: DbSession) -> RevokeResult:
    return RevokeResult(revoked=auth_service.revoke_other_sessions(db, user, auth.session))


@router.post("/delete", status_code=status.HTTP_204_NO_CONTENT, responses=_errors, summary="Delete your account")
def delete_account(body: AccountDeletion, user: CurrentUser, request: Request, db: DbSession) -> Response:
    """Needs the password and the confirmation phrase. Deletes the account, its sessions, saved
    progress, and Lab drafts. Published puzzles stay published."""
    auth_service.delete_account(db, settings_of(request), user, password=body.password)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookie(response, settings_of(request))
    response.headers["Cache-Control"] = "no-store"
    return response
