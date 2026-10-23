"""Accounts, sessions, and authentication rate limits.

* ``User``: a normalized, unique email, an Argon2id password hash, and a
  display name. Nothing else personal is stored.
* ``UserSession``: a server-side session. The browser holds a random id in
  an HttpOnly cookie; only its SHA-256 hash is stored here. A session is
  valid only while ``revoked_at`` is null and ``expires_at`` is in the future.
* ``AuthRateLimit``: fixed-window counters keyed by a hash of the scope and
  identifier (email, client address, or user id), shared by every worker.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.puzzle import _in

USER_STATUSES = ("active", "disabled")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("status", USER_STATUSES), name="status"),
        # Emails are stored already normalized (trimmed, lower-case).
        CheckConstraint("email = lower(btrim(email))", name="email_normalized"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # random UUID
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(16), server_default="active")
    password_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"

    bucket: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256(scope:identifier)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    count: Mapped[int] = mapped_column(Integer)
