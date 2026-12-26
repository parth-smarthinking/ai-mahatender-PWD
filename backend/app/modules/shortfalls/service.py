"""Asking a bidder for missing documents, by email or by hand, and closing the request."""

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import SessionDep
from app.core.problems import Conflict, Invalid, NotFound
from app.infrastructure.pdf.fonts import NotPrintable
from app.infrastructure.storage.s3 import Storage
from app.models import (
    Bid,
    BidShortfall,
    BidStatus,
    Criterion,
    EmailStatus,
    TenderStatus,
    User,
)
from app.modules.documents.fact_schemas import TECHNICAL_TYPES
from app.modules.documents.schemas import DocumentRead, DocumentUploaded
from app.modules.documents.upload import store_upload
from app.modules.jobs.service import JobQueue, new_job
from app.modules.shortfalls import letter as shortfall_letter
from app.modules.shortfalls.email import ShortfallLetter, build_message
from app.modules.shortfalls.items import (
    EMAIL_KIND,
    letter_for,
    missing_names,
    remaining_documents,
    shortfall_of,
    suggested_items,
)
from app.modules.shortfalls.schemas import (
    LetterPreview,
    ShortfallCreate,
    ShortfallPreview,
    ShortfallPreviewIn,
    ShortfallRead,
    ShortfallResend,
    SuggestedItem,
)
from app.modules.tenders.facts import IST
from app.modules.tenders.locking import lock_tender
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit

# A shortfall can be raised only while the bid is still being examined.
CAN_RAISE = {BidStatus.SUBMITTED, BidStatus.UNDER_EVALUATION, BidStatus.CLARIFICATION_REQUESTED}


CLOSED_TENDER = {TenderStatus.CANCELLED, TenderStatus.AWARDED}


LetterFormat = Literal["docx", "pdf"]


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
        raise Conflict("This tender is closed")
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    return bid, await shortfall_of(session, bid.id)


def _open(shortfall: BidShortfall | None) -> BidShortfall:
    if shortfall is None or shortfall.resolved_at is not None:
        raise Conflict("This bid has no open shortfall")
    return shortfall


async def get_shortfall(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
) -> ShortfallRead | None:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    shortfall = await shortfall_of(session, bid.id)
    return None if shortfall is None else await _read(session, shortfall)


async def preview_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallPreviewIn,
    session: AsyncSession,
    user: User,
) -> ShortfallPreview:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    missing = [item.model_dump(mode="json") for item in body.missing]
    letter = await letter_for(session, bid, missing, body.reply_by)
    message = build_message(get_settings(), "bidder@example.com", letter)
    text = message.get_body(("plain",))
    return ShortfallPreview(
        subject=str(message["Subject"]),
        text=text.get_content() if text is not None else "",
        letter=_letter_text(letter),
    )


def _letter_text(letter: ShortfallLetter) -> LetterPreview:
    says = shortfall_letter.content(letter, datetime.now(IST).date())
    return LetterPreview.model_validate(says, from_attributes=True)


async def saved_letter_text(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
) -> LetterPreview:
    """What the letter of the bid's shortfall says, to show it on the screen."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    shortfall = await shortfall_of(session, bid.id)
    if shortfall is None:
        raise NotFound("This bid has no shortfall")
    return _letter_text(await letter_for(session, bid, shortfall.missing, shortfall.reply_by))


async def get_items(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
) -> list[SuggestedItem]:
    """What is not met or not verified now, with a reason that can go to the bidder."""
    return await suggested_items(session, await get_bid_for(session, user, tender_id, bid_id))


async def _letter_file(
    session: SessionDep,
    user: User,
    bid: Bid,
    missing: list[dict[str, Any]],
    reply_by: Any,
    kind: LetterFormat,
) -> tuple[str, bytes]:
    """The letter's file name and the file. Each one made is audited."""
    letter = await letter_for(session, bid, missing, reply_by)
    if not letter.missing:
        raise Invalid("Name the missing documents")
    today = datetime.now(IST).date()
    draw = shortfall_letter.pdf if kind == "pdf" else shortfall_letter.docx
    try:
        file = await asyncio.to_thread(draw, letter, today)
    except NotPrintable:
        raise Invalid(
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
    return f"{safe}.{kind}", file


async def make_letter(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallPreviewIn,
    session: AsyncSession,
    user: User,
    format: LetterFormat = "docx",
) -> tuple[str, bytes]:
    """The letter for what is ticked in the popup. Nothing about the bid changes."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    missing = [item.model_dump(mode="json") for item in body.missing]
    return await _letter_file(session, user, bid, missing, body.reply_by, format)


async def saved_letter(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    format: LetterFormat = "docx",
) -> tuple[str, bytes]:
    """The letter of the bid's shortfall, again."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    shortfall = await shortfall_of(session, bid.id)
    if shortfall is None:
        raise NotFound("This bid has no shortfall")
    return await _letter_file(session, user, bid, shortfall.missing, shortfall.reply_by, format)


async def raise_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ShortfallCreate,
    session: AsyncSession,
    queue: JobQueue,
    user: User,
) -> ShortfallRead:
    bid, existing = await _locked(session, user, tender_id, bid_id)
    if existing is not None:
        raise Conflict("This bid already has a shortfall")
    if bid.status not in CAN_RAISE:
        raise Conflict("A shortfall cannot be raised on this bid")
    missing = [{**item.model_dump(mode="json"), "received": False} for item in body.missing]
    if not missing_names(missing):
        raise Invalid("Name the missing documents")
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


async def resend_shortfall(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: AsyncSession,
    queue: JobQueue,
    user: User,
    body: ShortfallResend | None = None,
) -> ShortfallRead:
    """Try again after a failed email, optionally to a corrected address."""
    bid, existing = await _locked(session, user, tender_id, bid_id)
    shortfall = _open(existing)
    if shortfall.email_status is not EmailStatus.FAILED:
        raise Conflict("Only a failed email can be sent again")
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


async def upload_remaining(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: AsyncSession,
    storage: Storage,
    queue: JobQueue,
    user: User,
    file: UploadFile,
    doc_type: str | None = None,
    item: int | None = None,
) -> DocumentUploaded:
    """A remaining document from the bidder: stored and checked like any bid file, but not
    read by the AI (that comes later). `item`: which document named in the email it is (its
    position in the list); none for an additional document."""
    bid, existing = await _locked(session, user, tender_id, bid_id)
    shortfall = _open(existing)
    if item is not None and item >= len(shortfall.missing):
        raise Invalid("No such missing document")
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


async def verify_remaining(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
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
