"""Request and response bodies for /v1/auth (specs/backend/02_auth.md). Extra fields are refused.

Password fields are plain strings on purpose: the password rules answer 422 weak_password
(app.core.security), not the generic validation_error.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from ..core.security import normalise_email, normalise_phone

Role = Literal["member", "content_editor", "finance", "admin", "super_admin"]
Status = Literal["pending_verification", "active", "suspended", "archived"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _plain_email(v: str) -> str:
    return (v or "").strip()[:254]


class RegisterIn(_In):
    email: str
    full_name: str
    password: str
    phone: str | None = None

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalise_email(v)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return normalise_phone(v)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not 2 <= len(v) <= 120:
            raise ValueError("enter your full name (2 to 120 characters)")
        return v


class VerifyEmailIn(_In):
    token: str


class SetupIn(_In):
    """The first super admin, from the staff page: user name (the email address) and password only."""
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalise_email(v)


class LoginIn(_In):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _plain_email(v)


class ForgotIn(_In):
    email: str

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _plain_email(v)


class ResetIn(_In):
    token: str
    new_password: str


class ChangeIn(_In):
    current_password: str
    new_password: str


class UserOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    email: str
    full_name: str
    phone: str | None
    role: Role
    status: Status
    email_verified_at: datetime | None
    permissions: list[str] = []  # BE-18 effective staff permission areas (empty for members)


class UserResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: UserOut


class MessageOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str


def user_out(row) -> UserOut:
    """Only the UserOut fields are copied: never password_hash, failed_login_count or locked_until."""
    return UserOut(**{k: row[k] for k in UserOut.model_fields if k in row})
