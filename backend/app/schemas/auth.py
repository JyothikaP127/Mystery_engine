"""Account and session request/response models.

Requests accept plain strings with generous size caps; the service checks
the content and answers with field-level messages in the standard
``validation_error`` shape. No response model has a field for a password,
password hash, or session id.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Size caps only (abuse protection); content rules live in app.services.auth.
Email = Annotated[str, StringConstraints(max_length=320)]
Password = Annotated[str, StringConstraints(max_length=1024)]
DisplayName = Annotated[str, StringConstraints(max_length=200)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(_Request):
    email: Email
    password: Password
    display_name: DisplayName


class LoginRequest(_Request):
    email: Email
    password: Password


class UserOut(_Response):
    id: str
    email: str
    display_name: str
    created_at: datetime


class SessionState(_Response):
    authenticated: bool
    user: UserOut | None = None
    csrf_token: str | None = Field(default=None, description="Send as X-CSRF-Token on every state-changing request.")
    expires_at: datetime | None = None


class ProfileUpdate(_Request):
    display_name: DisplayName


class PasswordChange(_Request):
    current_password: Password
    new_password: Password


class AccountDeletion(_Request):
    password: Password
    confirm: Literal["delete my account"] = Field(description='Must be exactly "delete my account".')


class RevokeResult(_Response):
    revoked: int
