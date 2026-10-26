"""Accounts: registration, sign-in, sessions, rate limits, and settings.

Security rules kept here:

* Emails are normalized (trimmed, lower-case) before every lookup.
* Sign-in failures get one message whether the account exists or not, and an
  unknown account costs the same password-hashing work as a wrong password.
* Every successful sign-in, registration, and password change issues a fresh
  session id and revokes the one the browser presented (no session fixation).
* A password change revokes every session of the account, then signs the
  current browser in again with a new session.
* Rate-limit counters are rows in PostgreSQL, so every worker shares them.
  A slot is reserved atomically *before* the slow password check and given
  back on success, so a burst of simultaneous guesses cannot slip past the
  limit (each guess must win its own slot first).
* Passwords, session ids, and CSRF tokens are never logged.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import (
    SESSION_TOKEN_RE,
    bucket_key,
    hash_password,
    needs_rehash,
    new_session_token,
    now,
    token_hash,
    verify_password,
)
from app.models.user import AuthRateLimit, User, UserSession

EMAIL_MAX = 254
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s.]{2,}$")
PASSWORD_MIN = 10
PASSWORD_MAX = 128
DISPLAY_NAME_MAX = 60
REGISTRATION_WINDOW = timedelta(hours=1)

# A short list of passwords that pass the length rule but are guessed first.
COMMON_PASSWORDS = frozenset({
    "password", "password1", "password12", "password123", "password1234", "passw0rd12", "1234567890",
    "12345678910", "0987654321", "1111111111", "qwertyuiop", "qwerty1234", "qwerty123456", "1q2w3e4r5t",
    "letmein123", "iloveyou12", "welcome123", "abc1234567", "admin12345", "changeme123", "mysteryengine",
    "mystery-engine", "enigmaverse", "enigma-verse", "detective1", "sherlock123",
})


@dataclass(frozen=True)
class IssuedSession:
    token: str  # goes into the cookie only; never logged or stored
    row: UserSession


# ---------------------------------------------------------------- validation


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


def _field_errors(errors: dict[str, str]) -> AppError:
    return AppError(422, "validation_error", "Please correct the highlighted fields.",
                    [{"loc": ["body", field], "msg": msg, "type": "value_error"} for field, msg in errors.items()])


def email_problem(email: str) -> str | None:
    if not email:
        return "Enter your email address."
    if len(email) > EMAIL_MAX:
        return f"Use an email address of at most {EMAIL_MAX} characters."
    if not EMAIL_RE.match(email):
        return "Enter a valid email address, like name@example.com."
    return None


def password_problem(password: str, email: str) -> str | None:
    if len(password) < PASSWORD_MIN:
        return f"Use at least {PASSWORD_MIN} characters."
    if len(password) > PASSWORD_MAX:
        return f"Use at most {PASSWORD_MAX} characters."
    if not password.strip():
        return "The password cannot be only spaces."
    lowered = password.lower()
    if len(set(password)) < 4:
        return "Use a less repetitive password."
    if lowered in COMMON_PASSWORDS:
        return "That password is too common. Choose something harder to guess."
    if email and (lowered == email or lowered == email.split("@", 1)[0]):
        return "Do not use your email address as your password."
    return None


def clean_display_name(raw: str) -> tuple[str, str | None]:
    name = " ".join(raw.split())
    if not name:
        return name, "Enter a display name."
    if len(name) > DISPLAY_NAME_MAX:
        return name, f"Use at most {DISPLAY_NAME_MAX} characters."
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cs") for ch in name):
        return name, "The display name contains characters that cannot be shown."
    return name, None


# --------------------------------------------------------------- rate limits


def _retry_after(window_start, window: timedelta) -> int:
    return max(1, int((window_start + window - now()).total_seconds()) + 1)


def _too_many(retry_after: int) -> AppError:
    minutes = max(1, round(retry_after / 60))
    return AppError(429, "too_many_attempts",
                    f"Too many attempts. Please wait about {minutes} minute{'s' if minutes != 1 else ''} and try again.",
                    {"retry_after_seconds": retry_after}, headers={"Retry-After": str(retry_after)})


def _hit(db: Session, bucket: str, window: timedelta) -> tuple[int, object]:
    """Count one event atomically (one statement, safe across workers)."""
    t = now()
    expired = AuthRateLimit.window_start <= t - window
    stmt = insert(AuthRateLimit).values(bucket=bucket, window_start=t, count=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[AuthRateLimit.bucket],
        set_={"count": case((expired, 1), else_=AuthRateLimit.count + 1),
              "window_start": case((expired, t), else_=AuthRateLimit.window_start)},
    ).returning(AuthRateLimit.count, AuthRateLimit.window_start)
    row = db.execute(stmt).one()
    return row.count, row.window_start


def _reserve(db: Session, bucket: str, limit: int, window: timedelta) -> None:
    """Take one attempt from the bucket, or refuse with 429 if it is used up.

    The increment and the check are one atomic statement, committed before any
    slow work, so simultaneous requests each see a distinct count.
    """
    count, started = _hit(db, bucket, window)
    db.commit()
    if count > limit:
        raise _too_many(_retry_after(started, window))


def _release(db: Session, bucket: str) -> None:
    """Give back one reserved attempt (used after a success)."""
    db.execute(update(AuthRateLimit).where(AuthRateLimit.bucket == bucket, AuthRateLimit.count > 0)
               .values(count=AuthRateLimit.count - 1))


def _reset(db: Session, bucket: str) -> None:
    db.execute(delete(AuthRateLimit).where(AuthRateLimit.bucket == bucket))


def _purge_old_counters(db: Session) -> None:
    db.execute(delete(AuthRateLimit).where(AuthRateLimit.window_start < now() - timedelta(days=2)))


def _check_password_attempts(db: Session, settings: Settings, user_id: str) -> str:
    bucket = bucket_key("password-user", user_id)
    _reserve(db, bucket, settings.auth_max_failures_per_account, timedelta(minutes=settings.auth_window_minutes))
    return bucket


def _password_failed(field: str) -> AppError:
    # The attempt was already counted by _check_password_attempts.
    return _field_errors({field: "That password is not correct."})


# ------------------------------------------------------------------ sessions


def _issue(db: Session, settings: Settings, user: User) -> IssuedSession:
    t = now()
    # Expired or revoked sessions can never be used again; drop this user's.
    db.execute(delete(UserSession).where(UserSession.user_id == user.id,
                                         (UserSession.expires_at <= t) | UserSession.revoked_at.is_not(None)))
    token = new_session_token()
    row = UserSession(user_id=user.id, token_hash=token_hash(token), created_at=t,
                      expires_at=t + timedelta(hours=settings.session_ttl_hours))
    db.add(row)
    db.flush()
    return IssuedSession(token=token, row=row)


def revoke_token(db: Session, token: str | None) -> None:
    """Revoke the session behind a cookie value (any user). Unknown values are ignored."""
    if token and SESSION_TOKEN_RE.match(token):
        db.execute(update(UserSession).where(UserSession.token_hash == token_hash(token),
                                             UserSession.revoked_at.is_(None)).values(revoked_at=now()))


def resolve(db: Session, token: str | None) -> tuple[User, UserSession] | None:
    """The user and session behind a cookie value, if it is currently valid."""
    if not token or not SESSION_TOKEN_RE.match(token):
        return None
    row = db.execute(select(UserSession, User).join(User, User.id == UserSession.user_id)
                     .where(UserSession.token_hash == token_hash(token))).one_or_none()
    if row is None:
        return None
    session_row, user = row
    if session_row.revoked_at is not None or session_row.expires_at <= now() or user.status != "active":
        return None
    return user, session_row


# ------------------------------------------------------------- registration


def register(db: Session, settings: Settings, *, email: str, password: str, display_name: str, client: str,
             previous_token: str | None) -> tuple[User, IssuedSession]:
    count, started = _hit(db, bucket_key("register-client", client), REGISTRATION_WINDOW)
    db.commit()  # counted even when the request is rejected below
    if count > settings.auth_max_registrations_per_client:
        raise _too_many(_retry_after(started, REGISTRATION_WINDOW))
    # The site-wide cap does not trust the client address at all.
    count, started = _hit(db, bucket_key("register-all", "all"), REGISTRATION_WINDOW)
    db.commit()
    if count > settings.auth_max_registrations_total:
        raise _too_many(_retry_after(started, REGISTRATION_WINDOW))

    email = normalize_email(email)
    name, name_problem = clean_display_name(display_name)
    errors = {}
    if problem := email_problem(email):
        errors["email"] = problem
    if problem := password_problem(password, email):
        errors["password"] = problem
    if name_problem:
        errors["display_name"] = name_problem
    if errors:
        raise _field_errors(errors)

    duplicate = AppError(409, "email_unavailable",
                         "This email address cannot be used to register. If you already have an account, sign in.",
                         [{"loc": ["body", "email"], "msg": "This email address cannot be used to register.",
                           "type": "value_error"}])
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise duplicate
    user = User(id=str(uuid.uuid4()), email=email, password_hash=hash_password(password), display_name=name,
                status="active")
    db.add(user)
    try:
        db.flush()
    except IntegrityError:  # registered concurrently with the same email
        db.rollback()
        raise duplicate from None
    revoke_token(db, previous_token)
    issued = _issue(db, settings, user)
    db.commit()
    return user, issued


# -------------------------------------------------------------------- sign in


def login(db: Session, settings: Settings, *, email: str, password: str, client: str,
          previous_token: str | None) -> tuple[User, IssuedSession]:
    email = normalize_email(email)
    window = timedelta(minutes=settings.auth_window_minutes)
    account_bucket = bucket_key("login-account", email)
    client_bucket = bucket_key("login-client", client)
    # Reserve an attempt in both buckets before the (slow) password check.
    _reserve(db, account_bucket, settings.auth_max_failures_per_account, window)
    _reserve(db, client_bucket, settings.auth_max_failures_per_client, window)

    user = None
    if email and len(email) <= EMAIL_MAX:
        user = db.scalars(select(User).where(User.email == email)).one_or_none()
    # verify_password does the same work when user is None.
    valid = verify_password(user.password_hash if user else None, password[:PASSWORD_MAX * 4])
    if not valid or user is None or user.status != "active":
        _purge_old_counters(db)  # the failure itself is already counted
        db.commit()
        raise AppError(401, "invalid_credentials", "The email address or password is incorrect.")

    # Success: this account starts afresh, and the client gets its slot back.
    _reset(db, account_bucket)
    _release(db, client_bucket)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    revoke_token(db, previous_token)
    issued = _issue(db, settings, user)
    db.commit()
    return user, issued


def logout(db: Session, token: str | None) -> None:
    revoke_token(db, token)
    db.commit()


def revoke_other_sessions(db: Session, user: User, current: UserSession) -> int:
    result = db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.id != current.id,
                                                  UserSession.revoked_at.is_(None)).values(revoked_at=now()))
    db.commit()
    return result.rowcount or 0


# ------------------------------------------------------------------- account


def update_profile(db: Session, user: User, display_name: str) -> User:
    name, problem = clean_display_name(display_name)
    if problem:
        raise _field_errors({"display_name": problem})
    user.display_name = name
    db.commit()
    db.refresh(user)
    return user


def change_password(db: Session, settings: Settings, user: User, *, current_password: str,
                    new_password: str) -> IssuedSession:
    bucket = _check_password_attempts(db, settings, user.id)
    if not verify_password(user.password_hash, current_password[:PASSWORD_MAX * 4]):
        raise _password_failed("current_password")
    if problem := password_problem(new_password, user.email):
        raise _field_errors({"new_password": problem})
    if new_password == current_password:
        raise _field_errors({"new_password": "Choose a password different from your current one."})
    _reset(db, bucket)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now()
    # Every existing session ends, including this one; this browser gets a new one.
    db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
               .values(revoked_at=now()))
    issued = _issue(db, settings, user)
    db.commit()
    return issued


def delete_account(db: Session, settings: Settings, user: User, *, password: str) -> None:
    """Delete the account and everything it owns (sessions, saved progress, Lab drafts).

    Published puzzles and their versions are shared content and are not
    touched. Anonymous answer-check records never referenced the account.
    """
    bucket = _check_password_attempts(db, settings, user.id)
    if not verify_password(user.password_hash, password[:PASSWORD_MAX * 4]):
        raise _password_failed("password")
    _reset(db, bucket)
    db.execute(delete(User).where(User.id == user.id))  # ON DELETE CASCADE removes owned rows
    db.commit()
