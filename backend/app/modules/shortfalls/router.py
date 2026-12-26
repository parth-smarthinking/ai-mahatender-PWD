"""Shortfall: documents missing from a bid, asked for by email or by a letter. No AI here.

GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall             the bid's shortfall (or null)
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/preview     the email, before it is sent
GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall/items       what is missing now, and why
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/letter      the letter as Word or PDF, before
                                                              it is saved (changes nothing)
GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall/letter      the letter of the saved shortfall
GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall/letter/text what that letter says
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall             send it, or without an email only
                                                              save it: bid -> 'shortfall'
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/resend      only after a failed email
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/documents   upload a document named in the
                                                              email (item = its number) or an
                                                              additional one (no item)
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/verify      close it: a named document with a
                                                              file counts as received; bid back
                                                              to under_evaluation

A bid has at most one shortfall. The email goes to the address the officer typed; where it
really ends up depends on the mail settings (Mailpit locally, a real server in production).
"""

import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status

from app.core.db import SessionDep
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import (
    User,
    UserRole,
)
from app.modules.documents.schemas import DocumentUploaded
from app.modules.identity.dependencies import require_roles
from app.modules.jobs.service import JobQueue
from app.modules.shortfalls import service
from app.modules.shortfalls.schemas import (
    LetterPreview,
    ShortfallCreate,
    ShortfallPreview,
    ShortfallPreviewIn,
    ShortfallRead,
    ShortfallResend,
    SuggestedItem,
)
from app.modules.shortfalls.service import LetterFormat

router = APIRouter(prefix="/tenders", tags=["shortfall"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]

PATH = "/{tender_id}/bids/{bid_id}/shortfall"
MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


def _file(format: LetterFormat, name: str, content: bytes) -> Response:
    return Response(
        content=content,
        media_type=MEDIA[format],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get(PATH, response_model=ShortfallRead | None)
async def get_shortfall(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> ShortfallRead | None:
    return await service.get_shortfall(tender_id, bid_id, session, user)


@router.post(f"{PATH}/preview", response_model=ShortfallPreview)
async def preview_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallPreviewIn,
    session: SessionDep,
    user: Officer,
) -> ShortfallPreview:
    return await service.preview_shortfall(tender_id, bid_id, body, session, user)


@router.get(f"{PATH}/items", response_model=list[SuggestedItem])
async def get_items(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> list[SuggestedItem]:
    """What is not met or not verified now, with a reason that can go to the bidder."""
    return await service.get_items(tender_id, bid_id, session, user)


@router.post(f"{PATH}/letter", response_class=Response)
async def make_letter(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallPreviewIn,
    session: SessionDep,
    user: Officer,
    format: LetterFormat = "docx",
) -> Response:
    """The letter for what is ticked in the popup. Nothing about the bid changes."""
    return _file(format, *await service.make_letter(tender_id, bid_id, body, session, user, format))


@router.get(f"{PATH}/letter", response_class=Response)
async def saved_letter(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    format: LetterFormat = "docx",
) -> Response:
    """The letter of the bid's shortfall, again."""
    return _file(format, *await service.saved_letter(tender_id, bid_id, session, user, format))


@router.get(f"{PATH}/letter/text", response_model=LetterPreview)
async def saved_letter_text(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> LetterPreview:
    """What the letter of the bid's shortfall says, to show it on the screen."""
    return await service.saved_letter_text(tender_id, bid_id, session, user)


@router.post(PATH, response_model=ShortfallRead, status_code=status.HTTP_201_CREATED)
async def raise_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallCreate,
    session: SessionDep,
    queue: QueueDep,
    user: Officer,
) -> ShortfallRead:
    return await service.raise_shortfall(tender_id, bid_id, body, session, queue, user)


@router.post(f"{PATH}/resend", response_model=ShortfallRead)
async def resend_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    queue: QueueDep,
    user: Officer,
    body: ShortfallResend | None = None,
) -> ShortfallRead:
    """Try again after a failed email, optionally to a corrected address."""
    return await service.resend_shortfall(tender_id, bid_id, session, queue, user, body)


@router.post(
    f"{PATH}/documents", response_model=DocumentUploaded, status_code=status.HTTP_201_CREATED
)
async def upload_remaining(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[str | None, Form(pattern=r"^[a-z][a-z0-9_]{2,79}$")] = None,
    item: Annotated[int | None, Form(ge=0, lt=50)] = None,
) -> DocumentUploaded:
    """A remaining document from the bidder: stored and checked like any bid file, but not
    read by the AI (that comes later). `item`: which document named in the email it is (its
    position in the list); none for an additional document."""
    return await service.upload_remaining(
        tender_id, bid_id, session, storage, queue, user, file, doc_type, item
    )


@router.post(f"{PATH}/verify", response_model=ShortfallRead)
async def verify_remaining(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
) -> ShortfallRead:
    """The officer has uploaded what the bidder sent. A document named in the email counts as
    received when a file was uploaded for it. Closes the shortfall and puts the bid back under
    evaluation."""
    return await service.verify_remaining(tender_id, bid_id, session, user)
