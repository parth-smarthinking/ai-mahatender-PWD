"""API shapes for users and login (Pydantic).

Schemas are separate from the database models on purpose: the API decides what goes in and
out. For example `UserRead` has no `password_hash`, so it can never leak in a response.
"""

import re
import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.models import UserRole
from app.schemas.text import OneLine

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalise_email(value: str) -> str:
    if "\x00" in value:  # PostgreSQL can't store it
        raise ValueError("not a valid email address")
    value = value.strip().lower()  # "Officer@PWD.gov.in" and "officer@pwd.gov.in" are one user
    if not _EMAIL.match(value):
        raise ValueError("not a valid email address")
    return value


Email = Annotated[str, Field(max_length=320), AfterValidator(_normalise_email)]
FullName = Annotated[str, OneLine, Field(min_length=2, max_length=200)]


class UserCreate(BaseModel):
    email: Email
    full_name: FullName
    role: UserRole
    password: str = Field(min_length=12, max_length=128)
    department_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None


class UserUpdate(BaseModel):
    """Only the fields that are sent are changed."""

    full_name: FullName | None = None
    role: UserRole | None = None
    is_active: bool | None = None
    # Link a bidder's account to an already registered firm (after checking who they are).
    # null removes the link.
    company_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _no_empty_values(self) -> Self:
        for name in ("full_name", "role", "is_active"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be empty; leave it out to keep it as it is")
        return self


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # build it straight from a User row

    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    department_id: uuid.UUID | None
    company_id: uuid.UUID | None
    created_at: datetime


class DepartmentRead(BaseModel):
    """An office that an account can belong to."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    name_mr: str | None


class MeRead(UserRead):
    """The signed-in user, with the name of their office for the page headings."""

    department_name: str | None = None
    department_name_mr: str | None = None


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    refresh_token: str  # works once; every renewal gives a new one
    refresh_expires_in: int  # seconds until the sign-in ends, whatever is renewed
    remember: bool  # "Keep me signed in": the browser may keep it after it is closed


class RefreshTokenIn(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=1000)
