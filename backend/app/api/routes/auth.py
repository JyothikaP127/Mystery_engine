"""Registration, sign-in, session state, and sign-out."""

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import (
    Auth,
    CurrentUser,
    DbSession,
    clear_session_cookie,
    client_id,
    no_store,
    set_session_cookie,
    settings_of,
)
from app.core.errors import AppError
from app.core.security import csrf_token_for
from app.schemas.arena import ErrorResponse
from app.schemas.auth import LoginRequest, RegisterRequest, SessionState, UserOut
from app.services import auth as auth_service
from app.services.auth import IssuedSession

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(no_store)])

_errors = {
    401: {"model": ErrorResponse, "description": "Not signed in, or wrong email or password"},
    403: {"model": ErrorResponse, "description": "Missing CSRF token or request from another site"},
    409: {"model": ErrorResponse, "description": "The email address cannot be used"},
    422: {"model": ErrorResponse, "description": "Field-level validation errors"},
    429: {"model": ErrorResponse, "description": "Too many attempts (see Retry-After)"},
}


def user_out(user) -> UserOut:
    return UserOut(id=user.id, email=user.email, display_name=user.display_name, created_at=user.created_at)


def signed_in(response: Response, request: Request, user, issued: IssuedSession) -> SessionState:
    set_session_cookie(response, settings_of(request), issued.token, issued.row.expires_at)
    return SessionState(authenticated=True, user=user_out(user), csrf_token=csrf_token_for(issued.token),
                        expires_at=issued.row.expires_at)


@router.get("/session", response_model=SessionState, summary="Is this browser signed in?")
def session_state(auth: Auth, request: Request, response: Response) -> SessionState:
    """Always 200. Signed in: the user and the CSRF token for this session. An expired, revoked, or
    unknown session cookie is cleared."""
    if auth.user is None:
        if auth.cookie_present:
            clear_session_cookie(response, settings_of(request))
        return SessionState(authenticated=False)
    return SessionState(authenticated=True, user=user_out(auth.user), csrf_token=auth.csrf_token,
                        expires_at=auth.session.expires_at)


@router.get("/me", response_model=UserOut, responses={401: _errors[401]}, summary="The signed-in user")
def me(user: CurrentUser) -> UserOut:
    return user_out(user)


@router.post("/register", response_model=SessionState, status_code=status.HTTP_201_CREATED, responses=_errors,
             summary="Create an account and sign in")
def register(body: RegisterRequest, request: Request, response: Response, db: DbSession) -> SessionState:
    settings = settings_of(request)
    user, issued = auth_service.register(
        db, settings, email=body.email, password=body.password, display_name=body.display_name,
        client=client_id(request), previous_token=request.cookies.get(settings.session_cookie_name))
    return signed_in(response, request, user, issued)


@router.post("/login", response_model=SessionState, responses=_errors, summary="Sign in")
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> SessionState:
    """A wrong password and an unknown email get the same 401 response."""
    settings = settings_of(request)
    user, issued = auth_service.login(
        db, settings, email=body.email, password=body.password, client=client_id(request),
        previous_token=request.cookies.get(settings.session_cookie_name))
    return signed_in(response, request, user, issued)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses={403: _errors[403]}, summary="Sign out")
def logout(auth: Auth, request: Request, db: DbSession) -> Response:
    """Revokes this session on the server and clears the cookie."""
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    if auth.user is not None:
        if not auth.csrf_ok:
            raise AppError(403, "csrf_failed", "This request could not be verified. Reload the page and try again.")
        auth_service.logout(db, auth.token)
    clear_session_cookie(response, settings_of(request))
    response.headers["Cache-Control"] = "no-store"
    return response
