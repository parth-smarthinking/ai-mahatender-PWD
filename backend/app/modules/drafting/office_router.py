"""The way the Word editor (Collabora) reads and saves a document: the WOPI protocol.

GET  /api/v1/office/files/{file}            about the document and what the officer may do
GET  /api/v1/office/files/{file}/contents   the Word file
POST /api/v1/office/files/{file}/contents   save it

Only the editor calls these, on our own network, with the key from "open in the editor".
"""

import asyncio
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.db import SessionDep
from app.infrastructure.storage.s3 import Storage, get_storage
from app.modules.drafting import editing
from app.modules.drafting.documents.generate import CONTENT_TYPES

log = logging.getLogger(__name__)
router = APIRouter(prefix="/office/files", tags=["office"], include_in_schema=False)

Key = Annotated[str, Query(alias="access_token")]
StorageDep = Annotated[Storage, Depends(get_storage)]


@router.get("/{file}")
async def about(file: str, key: Key, session: SessionDep, storage: StorageDep) -> dict[str, Any]:
    return await editing.file_info(session, storage, file, key, get_settings().cors_origins[0])


@router.get("/{file}/contents")
async def read(file: str, key: Key, session: SessionDep, storage: StorageDep) -> Response:
    data = await editing.read_file(session, storage, file, key)
    return Response(data, media_type=CONTENT_TYPES["docx"], headers={"Cache-Control": "no-store"})


@router.post("/{file}/contents")
async def save(
    file: str, key: Key, request: Request, session: SessionDep, storage: StorageDep,
    opened_at: Annotated[str, Header(alias="X-COOL-WOPI-Timestamp")] = "",
) -> JSONResponse:  # fmt: skip
    saved = await editing.save_file(session, storage, file, key, await request.body(), opened_at)
    if saved.conflict:  # the editor's own code for "changed by someone else"
        return JSONResponse({"COOLStatusCode": 1010}, 409)
    if saved.replaced:
        try:
            await asyncio.to_thread(storage.delete, saved.replaced)
        except Exception:  # only space is lost; nothing points to the file any more
            log.exception("could not delete the replaced Word file %s", saved.replaced)
    return JSONResponse({"LastModifiedTime": saved.moment})
