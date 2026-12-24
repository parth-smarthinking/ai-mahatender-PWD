"""The signatures in a bidder's files. Code finds and compares them; an officer decides.

GET  /api/v1/tenders/{id}/bids/{bid}/signatures                  all of them, and their status
POST /api/v1/tenders/{id}/bids/{bid}/signatures/find             search the files (again)
PUT  /api/v1/tenders/{id}/bids/{bid}/signatures/{sig}            approve it, mark it wrong, ...
GET  /api/v1/tenders/{id}/bids/{bid}/signatures/{sig}/picture    its picture, cut from the page

Approving one also passes the signatures of the same bid that are almost the same picture; the
others stay in review (app/services/signature_review.py). Nothing here is a proof that a
signature is genuine.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_roles
from app.core.db import SessionDep
from app.jobs.find_signatures import KIND
from app.models import (
    Bid,
    BidSignature,
    BidStatus,
    Document,
    Job,
    JobStatus,
    SignatureStatus,
    User,
    UserRole,
)
from app.schemas.signature import (
    LooksLike,
    SignatureDecision,
    SignatureList,
    SignatureRead,
    SimilarOne,
)
from app.services.access import get_bid_for
from app.services.audit import record_audit
from app.services.jobs import JobQueue, get_job_queue, new_job
from app.services.page_words import SHOWN
from app.services.signature_review import (
    SAME,
    like_decided,
    pass_on,
    signatures_of,
    similar_open,
)

router = APIRouter(prefix="/tenders/{tender_id}/bids/{bid_id}/signatures", tags=["signatures"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]

CLOSED = {BidStatus.QUALIFIED, BidStatus.DISQUALIFIED, BidStatus.WITHDRAWN}


def _open(bid: Bid) -> None:
    if bid.status in CLOSED:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This bid is already {bid.status.value}")


async def _files(session: AsyncSession, bid: Bid) -> list[Document]:
    query = select(Document).where(
        Document.bid_id == bid.id, Document.part_of.is_(None), Document.content_type.in_(SHOWN)
    )
    return list(await session.scalars(query))


async def _jobs(session: AsyncSession, files: list[Document]) -> dict[str, Job]:
    """The latest search of each file."""
    rows = await session.scalars(
        select(Job)
        .where(Job.kind == KIND, Job.payload["document_id"].astext.in_([str(f.id) for f in files]))
        .order_by(Job.created_at)
    )
    return {job.payload["document_id"]: job for job in rows}


def _read(one: BidSignature, all_: dict[uuid.UUID, BidSignature]) -> SignatureRead:
    source = all_.get(one.matched_id) if one.matched_id else like_decided(one, all_.values())
    waiting = one.status is SignatureStatus.REVIEW
    return SignatureRead(
        id=one.id,
        document_id=one.document_id,
        page=one.page,
        box=one.box,
        label=one.label,
        side=one.side,
        status=one.status,
        by_officer=one.decided_at is not None and not waiting,
        decided_at=one.decided_at,
        like=LooksLike(
            id=source.id,
            page=source.page,
            status=source.status,
            alike=one.alike.get(str(source.id), 0),
        )
        if source
        else None,
        would_pass=sum(
            other.status is SignatureStatus.REVIEW
            and other.decided_at is None
            and one.alike.get(str(other.id), 0) >= SAME
            for other in all_.values()
        )
        if waiting
        else 0,
        similar=[
            SimilarOne(id=other.id, page=other.page, alike=one.alike[str(other.id)])
            for other in similar_open(one, all_.values())[:24]
        ],
    )


async def _list(session: AsyncSession, bid: Bid) -> SignatureList:
    jobs = list((await _jobs(session, await _files(session, bid))).values())
    rows = await signatures_of(session, bid.id)
    pass_on(rows)  # the file of an approved one may be deleted since; not saved here
    going_on = [j for j in jobs if j.status in (JobStatus.QUEUED, JobStatus.RUNNING)]
    by_id = {row.id: row for row in rows}
    view = SignatureList(
        state="running"
        if going_on
        else "failed"
        if any(j.status is JobStatus.FAILED for j in jobs)
        else "done"
        if jobs
        else "none",
        percent=min((j.progress for j in going_on), default=100),
        signatures=[_read(row, by_id) for row in rows],
    )
    await session.rollback()
    return view


@router.get("", response_model=SignatureList)
async def list_signatures(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> SignatureList:
    return await _list(session, await get_bid_for(session, user, tender_id, bid_id))


@router.post("/find", response_model=SignatureList, status_code=status.HTTP_202_ACCEPTED)
async def find(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Officer, queue: QueueDep
) -> SignatureList:
    """Search every file of the bidder. What the officer decided before is kept."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    _open(bid)
    await session.refresh(bid, with_for_update=True)  # two clicks start it once
    files = await _files(session, bid)
    if not files:
        raise HTTPException(status.HTTP_409_CONFLICT, "Upload at least one bidder document")
    latest = await _jobs(session, files)
    started = []
    for file in files:
        job = latest.get(str(file.id))
        if job is None or job.status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            started.append(new_job(session, KIND, {"document_id": str(file.id)}))
    record_audit(
        session,
        action="signatures.search_started",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        after={"files": len(started)},
    )
    await session.commit()
    for job in started:
        queue.enqueue(job.id)
    return await _list(session, await get_bid_for(session, user, tender_id, bid_id))


async def _one(session: AsyncSession, bid: Bid, signature_id: uuid.UUID) -> BidSignature:
    found = await session.get(BidSignature, signature_id)
    if found is None or found.bid_id != bid.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Signature not found")
    return found


@router.put("/{signature_id}", response_model=SignatureList)
async def decide(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    signature_id: uuid.UUID,
    body: SignatureDecision,
    session: SessionDep,
    user: Officer,
) -> SignatureList:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await _one(session, bid, signature_id)
    rows = await signatures_of(session, bid.id, lock=True)
    await session.refresh(bid)  # as it is now that it is locked
    _open(bid)
    one = next((row for row in rows if row.id == signature_id), None)
    ticked = [r for r in rows if r.id in set(body.also) and r.id != signature_id]
    if one is None or len(ticked) != len(set(body.also) - {signature_id}):
        # A new search replaced it a moment ago
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Signature not found")
    if any(r.status is not SignatureStatus.REVIEW for r in ticked):
        raise HTTPException(status.HTTP_409_CONFLICT, "One of the ticked signatures is decided")
    before = {row.id: row.status for row in rows}
    old = {"status": one.status.value, "side": one.side.value}
    for row in (one, *ticked):
        row.status = SignatureStatus(body.status)
        row.side = body.side or row.side
        row.matched_id = None
        # Also for "review": what an officer put back is not passed again by itself
        row.decided_at, row.decided_by_id = datetime.now(UTC), user.id
    pass_on(rows)
    own = {one.id, *(r.id for r in ticked)}
    changed = [r for r in rows if r.id not in own and r.status is not before[r.id]]
    record_audit(
        session,
        action=f"signature.{body.status}",
        entity_type="bid_signature",
        entity_id=one.id,
        actor=user,
        before=old,
        after={
            "status": one.status.value,
            "side": one.side.value,
            "bid_id": str(bid.id),
            "document_id": str(one.document_id),
            "page": one.page,
            "ticked": [{"id": str(r.id), "page": r.page} for r in ticked],
            # The ones that changed with it because they are almost the same picture
            "with_it": [
                {"id": str(r.id), "page": r.page, "status": r.status.value} for r in changed
            ],
        },
    )
    await session.commit()
    return await _list(session, await get_bid_for(session, user, tender_id, bid_id))


@router.get("/{signature_id}/picture")
async def picture(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    signature_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
) -> Response:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    found = await _one(session, bid, signature_id)
    await session.refresh(found, ["picture"])
    return Response(
        found.picture,
        media_type="image/jpeg",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )
