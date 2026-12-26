"""Checks for values typed by a person: short text (names, titles, references) and dates."""

import re
from datetime import UTC, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator

# Control characters other than tab and line breaks. PostgreSQL refuses NUL outright.
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def one_line(value: Any) -> Any:
    """Trim, and turn every run of spaces or line breaks into one space.

    Runs before the length checks, so a name of only spaces counts as empty."""
    if not isinstance(value, str):
        return value  # pydantic reports the wrong type
    if _CONTROL.search(value):
        raise ValueError("contains characters that can't be used in text")
    return " ".join(value.split())


OneLine = BeforeValidator(one_line)


def _possible_year(value: datetime) -> datetime:
    """Refuses only typing slips such as the year 0026; old and future tenders are fine."""
    latest = datetime.now(UTC).year + 20
    if not 1990 <= value.year <= latest:
        raise ValueError(f"the year must be between 1990 and {latest}")
    return value


PossibleYear = AfterValidator(_possible_year)
PossibleDate = Annotated[datetime, PossibleYear]
