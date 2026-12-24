"""API shapes for the technical evaluation report."""

from datetime import date

from pydantic import BaseModel, Field, field_validator


def _clean(value: str) -> str:
    return " ".join(value.split())


class SignatoryIn(BaseModel):
    role: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=120)
    designation: str = Field(default="", max_length=120)

    @field_validator("role", "name", "designation")
    @classmethod
    def _tidy(cls, value: str) -> str:
        return _clean(value)


class ReportCreate(BaseModel):
    office: str = Field(min_length=1, max_length=200)  # e.g. "Executive Engineer, Raigad ..."
    envelope_opened_on: date | None = None
    place: str | None = Field(default=None, max_length=100)
    signatories: list[SignatoryIn] = Field(min_length=1, max_length=10)

    @field_validator("office")
    @classmethod
    def _tidy_office(cls, value: str) -> str:
        value = _clean(value)
        if not value:
            raise ValueError("Office is required")
        return value

    @field_validator("place")
    @classmethod
    def _tidy_place(cls, value: str | None) -> str | None:
        cleaned = _clean(value or "")
        return cleaned or None
