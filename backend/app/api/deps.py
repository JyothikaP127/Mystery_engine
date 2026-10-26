"""Request authentication: who is calling, and may this request change things.

The identity always comes from the server-side session behind the HttpOnly
cookie, never from anything the client says about itself.

CSRF: a state-changing request (POST/PUT/PATCH/DELETE) acts for the signed-in
user only when it also carries the session's CSRF token in ``X-CSRF-Token``.
Three dependency flavours apply that rule:

* ``CurrentUser``: must be signed in; a write without the token gets 403.
* ``LabUser``: optional sign-in; a signed-in write without the token gets 403.
* ``Player``: optional sign-in for public game endpoints; a write without the
  token is served anonymously (nothing is recorded to the account).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import csrf_matches, csrf_token_for
from app.db.session import get_db
from app.models.user import User, UserSession
from app.services import auth as auth_service

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "X-CSRF-Token"

DbSession = Annotated[Session, Depends(get_db)]


@dataclass(frozen=True)
class AuthContext:
    user: User | None
    session: UserSession | None
    token: str | None       # the cookie value, only when it names a valid session
    cookie_present: bool
    csrf_ok: bool
    safe_method: bool

    @property
    def csrf_token(self) -> str | None:
        return csrf_token_for(self.token) if self.token else None


def settings_of(request: Request) -> Settings:
    return request.app.state.settings


def client_id(request: Request) -> str:
    """The client address (behind a proxy, run uvicorn with --proxy-headers)."""
    return request.client.host if request.client else "unknown"


def get_auth(request: Request, db: DbSession) -> AuthContext:
    raw = request.cookies.get(settings_of(request).session_cookie_name)
    resolved = auth_service.resolve(db, raw)
    safe = request.method in SAFE_METHODS
    if resolved is None:
        return AuthContext(None, None, None, raw is not None, False, safe)
    user, session_row = resolved
    return AuthContext(user, session_row, raw, True, csrf_matches(raw, request.headers.get(CSRF_HEADER)), safe)


Auth = Annotated[AuthContext, Depends(get_auth)]


def _csrf_failed() -> AppError:
    return AppError(403, "csrf_failed", "This request could not be verified. Reload the page and try again.")


def require_user(auth: Auth) -> User:
    if auth.user is None:
        raise AppError(401, "not_authenticated", "Sign in to continue.")
    if not auth.safe_method and not auth.csrf_ok:
        raise _csrf_failed()
    return auth.user


def lab_user(auth: Auth) -> User | None:
    if auth.user is not None and not auth.safe_method and not auth.csrf_ok:
        raise _csrf_failed()
    return auth.user


def player(auth: Auth) -> User | None:
    if auth.user is None or (not auth.safe_method and not auth.csrf_ok):
        return None
    return auth.user


CurrentUser = Annotated[User, Depends(require_user)]
LabUser = Annotated[User | None, Depends(lab_user)]
Player = Annotated[User | None, Depends(player)]


def no_store(response: Response) -> None:
    """Private, per-user responses must not be cached by browsers or proxies."""
    response.headers["Cache-Control"] = "no-store"


def revalidate(response: Response) -> None:
    """Public responses that can change (a puzzle can be unpublished): caches must check before reuse."""
    response.headers["Cache-Control"] = "no-cache"


# -------------------------------------------------------------------- cookie


def set_session_cookie(response: Response, settings: Settings, token: str, expires_at: datetime) -> None:
    response.set_cookie(
        settings.session_cookie_name, token,
        max_age=settings.session_ttl_hours * 3600, expires=expires_at,
        path="/api", secure=settings.cookie_secure, httponly=True, samesite=settings.session_cookie_samesite,
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(settings.session_cookie_name, path="/api", secure=settings.cookie_secure, httponly=True,
                           samesite=settings.session_cookie_samesite)
