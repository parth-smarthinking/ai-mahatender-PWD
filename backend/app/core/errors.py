"""Plain answers for problems outside a request's own code, instead of a bare 500."""

import logging

from botocore.exceptions import BotoCoreError
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError

logger = logging.getLogger(__name__)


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
    app.add_exception_handler(DataError, _bad_value)
    app.add_exception_handler(OperationalError, _unavailable)
    app.add_exception_handler(ConnectionRefusedError, _unavailable)  # PostgreSQL is down
    app.add_exception_handler(BotoCoreError, _unavailable)  # the file storage is down
