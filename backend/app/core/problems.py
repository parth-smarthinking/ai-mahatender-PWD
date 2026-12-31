"""Reasons why a feature refuses an operation, in words for the person who asked.

Services raise these instead of FastAPI's HTTPException, so the same code can run in a request,
a worker or a script. `app/core/errors.py` turns them into the API's usual answer
({"detail": ...} with the right status); no router has to translate them one by one.
"""

from typing import Any


class Problem(Exception):
    """`detail` is what the caller sees: a sentence, or a dict with a `code` for the screen."""

    def __init__(self, detail: Any) -> None:
        super().__init__(detail)
        self.detail = detail


class BadRequest(Problem):
    """The request can't be served for this account."""


class Unauthorized(Problem):
    """We don't know who is asking: they must sign in (again)."""


class Forbidden(Problem):
    """This user may see it but not do this."""


class NotFound(Problem):
    """It does not exist, or this user may not know that it does."""


class Conflict(Problem):
    """Its current state doesn't allow this now."""


class TooLarge(Problem):
    """The file is over the size limit."""


class UnsupportedFile(Problem):
    """This kind of file is not accepted."""


class Invalid(Problem):
    """A value is missing or wrong."""


class BadGateway(Problem):
    """An outside service (the AI) gave no usable answer."""


class Unavailable(Problem):
    """An outside service is switched off or can't be reached."""
