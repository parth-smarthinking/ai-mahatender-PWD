"""Changing the Word file of a draft's version in the app's Word editor.

An officer opens a document: they get the editor's address and a key. The editor uses the key to
read and save that one document (office_router.py). The key alone is not enough: at every call
the officer must still be active and signed in, and the version not approved yet.
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.problems import Conflict, NotFound, TooLarge, Unauthorized
from app.infrastructure.office.convert import only_text
from app.infrastructure.office.editor import editor_url
from app.infrastructure.storage.s3 import Storage
from app.models import TenderDraft, TenderDraftVersion, User, UserRole
from app.modules.drafting.drafts import WORD_DOCS, save_word
from app.modules.drafting.schemas import EditorRead
from app.modules.identity.sessions import is_revoked
from app.services.access import can_access_department

KEY_HOURS = 12  # as long as a sign-in; it ends earlier with the sign-in
EDITORS = (UserRole.ADMIN, UserRole.TENDER_OFFICER)


def file_id(version: TenderDraftVersion, doc: str) -> str:
    return f"{version.id}-{doc}"


def _secret() -> tuple[str, str]:
    settings = get_settings()
    return settings.jwt_secret_key.get_secret_value(), settings.jwt_algorithm


def open_editor(
    draft: TenderDraft, version: TenderDraftVersion, doc: str, user: User,
    sign_in_id: uuid.UUID | None, language: str,
) -> EditorRead:  # fmt: skip
    _may_change(draft, version, doc)
    ends = datetime.now(UTC) + timedelta(hours=KEY_HOURS)
    claims: dict[str, Any] = {
        "typ": "office", "sub": str(user.id), "file": file_id(version, doc), "exp": ends,
        "sid": str(sign_in_id) if sign_in_id else None,
    }  # fmt: skip
    secret, algorithm = _secret()
    path = f"{get_settings().api_v1_prefix}/office/files/{file_id(version, doc)}"
    return EditorRead(
        url=editor_url(path, "mr" if language == "mr" else "en-GB"),
        access_token=jwt.encode(claims, secret, algorithm=algorithm),
        access_token_ttl=int(ends.timestamp() * 1000),
    )


def _may_change(draft: TenderDraft, version: TenderDraftVersion, doc: str) -> None:
    if version.word_files is None or doc not in WORD_DOCS:
        raise NotFound("This version has no Word file to edit")
    if version.approved_at is not None:
        raise Conflict("This version is approved: it can't be changed any more")
    if version.draft_revision != draft.revision:
        raise Conflict("The values in the form changed: generate the documents again first")


@dataclass
class Opened:
    draft: TenderDraft
    version: TenderDraftVersion
    doc: str
    user: User

    @property
    def key(self) -> str:
        assert self.version.word_files is not None
        return self.version.word_files[self.doc]


async def _open(session: AsyncSession, file: str, key: str, *, lock: bool = False) -> Opened:
    """The document a key is for. Refuses a key for another document, or no longer allowed."""
    refused = Unauthorized("Not allowed")
    secret, algorithm = _secret()
    try:
        claims = jwt.decode(
            key, secret, algorithms=[algorithm], options={"require": ["sub", "exp"]}
        )
        user_id = uuid.UUID(claims["sub"])
        sign_in = uuid.UUID(claims["sid"]) if claims.get("sid") else None
        version_id, doc = uuid.UUID(file[:36]), file[37:]
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise refused from exc
    if claims.get("typ") != "office" or claims.get("file") != file or doc not in WORD_DOCS:
        raise refused
    user = await session.get(User, user_id)
    if user is None or not user.is_active or user.role not in EDITORS:
        raise refused
    if sign_in and await is_revoked(session, sign_in):  # signed out
        raise refused
    query = select(TenderDraftVersion).where(TenderDraftVersion.id == version_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    version = await session.scalar(query)
    draft = await session.get(TenderDraft, version.draft_id) if version else None
    if version is None or draft is None or not can_access_department(user, draft.department_id):
        raise NotFound("Not found")
    if version.word_files is None:
        raise NotFound("Not found")
    return Opened(draft, version, doc, user)


def _is_open(found: Opened) -> bool:
    return (
        found.version.approved_at is None and found.version.draft_revision == found.draft.revision
    )


def _moment(version: TenderDraftVersion) -> str:
    saved = (version.word_saved_at or version.created_at).astimezone(UTC)
    return saved.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


async def file_info(
    session: AsyncSession, storage: Storage, file: str, key: str, app_origin: str
) -> dict[str, Any]:
    """What the editor wants to know before it opens the document (WOPI CheckFileInfo)."""
    found = await _open(session, file, key)
    size = await asyncio.to_thread(storage.size, found.key)
    notice = str(found.version.values.get("notice_no") or "")
    return {
        "BaseFileName": f"Notice{notice}_{found.doc}.docx",
        "Size": size,
        "OwnerId": str(found.draft.created_by_id or found.draft.id),
        "UserId": str(found.user.id),
        "UserFriendlyName": found.user.full_name,
        "Version": str(found.version.word_revision),
        "LastModifiedTime": _moment(found.version),
        "UserCanWrite": _is_open(found),
        "UserCanNotWriteRelative": True,  # no "save as"
        # The document stays in the app until it is approved
        "DisablePrint": True,
        "DisableExport": True,
        "HidePrintOption": True,
        "HideExportOption": True,
        "PostMessageOrigin": app_origin,  # so the page can ask the editor to save
    }


async def read_file(session: AsyncSession, storage: Storage, file: str, key: str) -> bytes:
    found = await _open(session, file, key)
    return await asyncio.to_thread(storage.read, found.key)


@dataclass(frozen=True)
class Saved:
    moment: str
    conflict: bool = False  # someone else's version was saved in between
    replaced: str | None = None  # the stored file nobody uses any more


async def save_file(
    session: AsyncSession, storage: Storage, file: str, key: str, data: bytes, opened_at: str
) -> Saved:
    """The editor saves. Refused once the version is approved or its form was changed."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    if len(data) > limit:
        raise TooLarge(f"The file is larger than {get_settings().max_upload_mb} MB")
    await asyncio.to_thread(only_text, data)
    found = await _open(session, file, key, lock=True)
    if not _is_open(found):
        raise Conflict("This version can't be changed any more")
    if opened_at and opened_at != _moment(found.version):
        return Saved(_moment(found.version), conflict=True)
    old = await save_word(session, storage, found.draft, found.version, found.doc, data, found.user)
    await session.commit()
    return Saved(_moment(found.version), replaced=old)
