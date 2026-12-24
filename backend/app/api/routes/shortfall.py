"""Shortfall: documents missing from a bid, asked for by email or by a letter. No AI here.

GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall             the bid's shortfall (or null)
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/preview     the email, before it is sent
GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall/items       what is missing now, and why
POST /api/v1/tenders/{id}/bids/{bid_id}/shortfall/letter      the letter as Word or PDF, before
                                                              it is saved (changes nothing)
GET  /api/v1/tenders/{id}/bids/{bid_id}/shortfall/letter      the letter of the saved shortfall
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

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status

from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.db import SessionDep
from app.models import (
    Bid,
    BidShortfall,
    BidStatus,
    Criterion,
    EmailStatus,
    TenderStatus,
    User,
    UserRole,
)
from app.reports import shortfall_letter
from app.reports.fonts import NotPrintable
from app.schemas.shortfall import (
    ShortfallCreate,
    ShortfallPreview,
    ShortfallPreviewIn,
    ShortfallRead,
    ShortfallResend,
    SuggestedItem,
)
from app.schemas.tender import DocumentRead, DocumentUploaded
from app.schemas.verification import TECHNICAL_TYPES
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit
from app.services.checklists import lock_tender
from app.services.criteria import IST
from app.services.document_upload import store_upload
from app.services.jobs import JobQueue, get_job_queue, new_job
from app.services.shortfall_email import build_message
from app.services.shortfalls import (
    EMAIL_KIND,
    letter_for,
    missing_names,
    remaining_documents,
    shortfall_of,
    suggested_items,
)
from app.services.storage import Storage, get_storage

router = APIRouter(prefix="/tenders", tags=["shortfall"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]

# A shortfall can be raised only while the bid is still being examined.
CAN_RAISE = {BidStatus.SUBMITTED, BidStatus.UNDER_EVALUATION, BidStatus.CLARIFICATION_REQUESTED}
CLOSED_TENDER = {TenderStatus.CANCELLED, TenderStatus.AWARDED}
PATH = "/{tender_id}/bids/{bid_id}/shortfall"
LetterFormat = Literal["docx", "pdf"]
MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
}


async def _read(session: SessionDep, shortfall: BidShortfall) -> ShortfallRead:
    view = ShortfallRead.model_validate(shortfall)
    documents = await remaining_documents(session, shortfall)
    view.documents = [DocumentRead.model_validate(d) for d in documents]
    present = {d.id for d in documents}
    for item in view.missing:  # a file deleted since is no longer counted
        item.documents = [i for i in item.documents if i in present]
    return view


async def _locked(
    session: SessionDep, user: User, tender_id: uuid.UUID, bid_id: uuid.UUID
) -> tuple[Bid, BidShortfall | None]:
    tender = await get_tender_for(session, user, tender_id)
    if tender.status in CLOSED_TENDER:
        raise HTTPException(status.HTTP_409_CONFLICT, "This tender is closed")
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    return bid, await shortfall_of(session, bid.id)


def _open(shortfall: BidShortfall | None) -> BidShortfall:
    if shortfall is None or shortfall.resolved_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid has no open shortfall")
    return shortfall


@router.get(PATH, response_model=ShortfallRead | None)
async def get_shortfall(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> ShortfallRead | None:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    shortfall = await shortfall_of(session, bid.id)
    return None if shortfall is None else await _read(session, shortfall)


@router.post(f"{PATH}/preview", response_model=ShortfallPreview)
async def preview_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallPreviewIn,
    session: SessionDep,
    user: Officer,
) -> ShortfallPreview:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    missing = [item.model_dump(mode="json") for item in body.missing]
    letter = await letter_for(session, bid, missing, body.reply_by)
    message = build_message(get_settings(), "bidder@example.com", letter)
    text = message.get_body(("plain",))
    return ShortfallPreview(
        subject=str(message["Subject"]), text=text.get_content() if text is not None else ""
    )


@router.get(f"{PATH}/items", response_model=list[SuggestedItem])
async def get_items(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> list[SuggestedItem]:
    """What is not met or not verified now, with a reason that can go to the bidder."""
    return await suggested_items(session, await get_bid_for(session, user, tender_id, bid_id))


async def _letter_file(
    session: SessionDep,
    user: User,
    bid: Bid,
    missing: list[dict[str, Any]],
    reply_by: Any,
    kind: str,
) -> Response:
    letter = await letter_for(session, bid, missing, reply_by)
    if not letter.missing:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the missing documents")
    today = datetime.now(IST).date()
    draw = shortfall_letter.pdf if kind == "pdf" else shortfall_letter.docx
    try:
        file = await asyncio.to_thread(draw, letter, today)
    except NotPrintable:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "This letter has letters that the PDF can't show. Download it as Word.",
        ) from None
    record_audit(
        session,
        action="bid.shortfall_letter",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        after={"format": kind, "missing": [item.name for item in letter.missing]},
    )
    await session.commit()
    name = f"Shortfall-Letter-{letter.bidder}-{letter.tender_ref}"
    safe = "-".join("".join(ch if ch.isalnum() else " " for ch in name).split())[:120]
    return Response(
        content=file,
        media_type=MEDIA[kind],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'{safe}.{kind}')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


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
    bid = await get_bid_for(session, user, tender_id, bid_id)
    missing = [item.model_dump(mode="json") for item in body.missing]
    return await _letter_file(session, user, bid, missing, body.reply_by, format)


@router.get(f"{PATH}/letter", response_class=Response)
async def saved_letter(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    format: LetterFormat = "docx",
) -> Response:
    """The letter of the bid's shortfall, again."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    shortfall = await shortfall_of(session, bid.id)
    if shortfall is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This bid has no shortfall")
    return await _letter_file(session, user, bid, shortfall.missing, shortfall.reply_by, format)


@router.post(PATH, response_model=ShortfallRead, status_code=status.HTTP_201_CREATED)
async def raise_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallCreate,
    session: SessionDep,
    queue: QueueDep,
    user: Officer,
) -> ShortfallRead:
    bid, existing = await _locked(session, user, tender_id, bid_id)
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid already has a shortfall")
    if bid.status not in CAN_RAISE:
        raise HTTPException(status.HTTP_409_CONFLICT, "A shortfall cannot be raised on this bid")
    missing = [{**item.model_dump(mode="json"), "received": False} for item in body.missing]
    if not missing_names(missing):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name the missing documents")
    shortfall = BidShortfall(
        id=uuid.uuid4(),
        bid_id=bid.id,
        missing=missing,
        email=body.email.strip() if body.email else None,
        reply_by=body.reply_by,
        email_status=EmailStatus.QUEUED if body.email else EmailStatus.BY_HAND,
        created_by=user.id,
    )
    session.add(shortfall)
    before = bid.status.value
    bid.status = BidStatus.SHORTFALL
    job = None
    if shortfall.email:
        payload = {"shortfall_id": str(shortfall.id), "bid_id": str(bid.id)}
        job = new_job(session, EMAIL_KIND, payload)
    record_audit(
        session,
        action="bid.shortfall_sent",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={"status": before},
        after={
            "status": bid.status.value,
            "email": shortfall.email,
            "missing": missing_names(missing),
            "reply_by": body.reply_by.isoformat() if body.reply_by else None,
        },
    )
    await session.commit()
    await session.refresh(shortfall)
    if job is not None:
        queue.enqueue(job.id)  # only now: the rows the worker reads are saved
    return await _read(session, shortfall)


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
    bid, existing = await _locked(session, user, tender_id, bid_id)
    shortfall = _open(existing)
    if shortfall.email_status is not EmailStatus.FAILED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a failed email can be sent again")
    if body is not None and body.email:
        shortfall.email = body.email.strip()
    shortfall.email_status = EmailStatus.QUEUED
    shortfall.email_error = None
    job = new_job(session, EMAIL_KIND, {"shortfall_id": str(shortfall.id), "bid_id": str(bid.id)})
    record_audit(
        session,
        action="bid.shortfall_resent",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        after={"email": shortfall.email},
    )
    await session.commit()
    await session.refresh(shortfall)
    queue.enqueue(job.id)
    return await _read(session, shortfall)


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
    bid, existing = await _locked(session, user, tender_id, bid_id)
    shortfall = _open(existing)
    if item is not None and item >= len(shortfall.missing):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No such missing document")
    shortfall_id = shortfall.id
    if doc_type is None:  # the officer chose the document, not a type: work the type out
        doc_type = await _type_for(session, shortfall, item)
    tender = await get_tender_for(session, user, tender_id)
    uploaded = await store_upload(
        session=session,
        storage=storage,
        queue=queue,
        user=user,
        tender=tender,
        bid=bid,
        file=file,
        doc_type=doc_type,
        read_with_ai=False,
    )
    if item is not None:  # store_upload has committed: link the file to its item
        again = await session.get(BidShortfall, shortfall_id, with_for_update=True)
        if again is not None:
            missing = [dict(m) for m in again.missing]
            missing[item]["documents"] = [
                *missing[item].get("documents", []),
                str(uploaded.document.id),
            ]
            again.missing = missing  # a new list, so the JSONB change is saved
            await session.commit()
    return uploaded


async def _type_for(session: SessionDep, shortfall: BidShortfall, item: int | None) -> str:
    """The type of an uploaded remaining document: the first evidence type of the requirement
    it answers, else "technical_other" (additional documents, and names typed by hand)."""
    criterion_id = shortfall.missing[item].get("criterion_id") if item is not None else None
    if criterion_id:
        criterion = await session.get(Criterion, uuid.UUID(str(criterion_id)))
        for doc_type in (criterion.evidence_doc_types or []) if criterion else []:
            if doc_type in TECHNICAL_TYPES:
                return str(doc_type)
    return "technical_other"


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
    bid, existing = await _locked(session, user, tender_id, bid_id)
    shortfall = _open(existing)
    present = {str(d.id) for d in await remaining_documents(session, shortfall)}
    shortfall.missing = [
        {**item, "received": any(i in present for i in item.get("documents", []))}
        for item in shortfall.missing
    ]
    shortfall.resolved_at = datetime.now(UTC)
    shortfall.resolved_by = user.id
    bid.status = BidStatus.UNDER_EVALUATION
    bid.verification_dirty = True  # new files: the results should be checked again
    record_audit(
        session,
        action="bid.shortfall_verified",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={"status": BidStatus.SHORTFALL.value},
        after={
            "status": bid.status.value,
            "received": [i["name"] for i in shortfall.missing if i["received"]],
            "not_received": [i["name"] for i in shortfall.missing if not i["received"]],
        },
    )
    await session.commit()
    await session.refresh(shortfall)
    return await _read(session, shortfall)
