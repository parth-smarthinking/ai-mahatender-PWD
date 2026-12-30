"""Plain answers for problems outside a request's own code, instead of a bare 500."""

import logging

from botocore.exceptions import BotoCoreError
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError

from app.core import problems

logger = logging.getLogger(__name__)


STATUS: dict[type[problems.Problem], int] = {
    problems.BadRequest: status.HTTP_400_BAD_REQUEST,
    problems.Unauthorized: status.HTTP_401_UNAUTHORIZED,
    problems.Forbidden: status.HTTP_403_FORBIDDEN,
    problems.NotFound: status.HTTP_404_NOT_FOUND,
    problems.Conflict: status.HTTP_409_CONFLICT,
    problems.TooLarge: status.HTTP_413_CONTENT_TOO_LARGE,
    problems.UnsupportedFile: status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    problems.Invalid: status.HTTP_422_UNPROCESSABLE_CONTENT,
    problems.BadGateway: status.HTTP_502_BAD_GATEWAY,
    problems.Unavailable: status.HTTP_503_SERVICE_UNAVAILABLE,
}


async def _refused(request: Request, exc: Exception) -> JSONResponse:
    """A feature said no (app/core/problems.py): the same answer as an HTTPException gives."""
    assert isinstance(exc, problems.Problem)
    return JSONResponse({"detail": exc.detail}, STATUS[type(exc)])


async def _bad_value(request: Request, exc: Exception) -> JSONResponse:
    # The database refused a value, e.g. a NUL character deep inside a letter's text. The
    # value itself is not logged: it may be a bidder's.
    logger.warning("%s %s: the database refused a value", request.method, request.url.path)
    return JSONResponse(
        {"detail": "One of the values can't be saved. Check for unusual characters."},
        status.HTTP_422_UNPROCESSABLE_CONTENT,
    )


async def _unavailable(request: Request, exc: Exception) -> JSONResponse:
    logger.error("%s %s: %s", request.method, request.url.path, type(exc).__name__, exc_info=exc)
    return JSONResponse(
        {"detail": "The file storage or database can't be reached. Try again in a minute."},
        status.HTTP_503_SERVICE_UNAVAILABLE,
        headers={"Retry-After": "60"},
    )


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(problems.Problem, _refused)
    app.add_exception_handler(DataError, _bad_value)
    app.add_exception_handler(OperationalError, _unavailable)
    app.add_exception_handler(ConnectionRefusedError, _unavailable)  # PostgreSQL is down
    app.add_exception_handler(BotoCoreError, _unavailable)  # the file storage is down
