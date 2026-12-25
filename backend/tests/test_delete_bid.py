"""Removing a bidder removes everything that belongs to it, and nothing else."""

import uuid
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs.runner import SessionFactory
from app.models import (
    AuditLog,
    Bid,
    BidShortfall,
    BidSignature,
    BidStatus,
    CriterionResult,
    Document,
    SavedReading,
    SignerSide,
)
from app.services.reuse import KEY
from app.services.storage import Storage
from tests.test_document_parts import identify, labels, upload
from tests.test_officer_flow import officer_flow


def _id(path: str) -> uuid.UUID:
    return uuid.UUID(path.rsplit("/", 1)[1])


async def test_a_removed_bidder_takes_all_its_files_along(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    removed = flow.bid
    llm = labels("emd_receipt", "pan_details", "pan_details")
    first = await upload(flow, 3, llm)
    await identify(flow, db_session, first, llm)  # its documents are rows of their own
    second = await flow.upload("electrical_contractor_licence")
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    db_session.add_all(
        [
            CriterionResult(
                bid_id=_id(removed), criterion_id=uuid.UUID(draft[0]["id"]),
                system_status="UNCLEAR", system_reason="", evaluated_at=func.now(),
            ),
            BidSignature(
                bid_id=_id(removed), document_id=_id(first), page=1, box=[0, 0, 1, 1],
                side=next(iter(SignerSide)), picture=b"x", strokes=b"x",
            ),
            BidShortfall(bid_id=_id(removed), missing=[]),
        ]
    )  # fmt: skip
    await db_session.commit()

    await flow.add_bid("BID-2", "Other Electricals")
    kept = await flow.upload("emd_receipt")
    query = select(Document.id, Document.storage_key).where(Document.part_of.is_(None))
    keys: dict[Any, str] = {row.id: row.storage_key for row in await db_session.execute(query)}
    assert len(keys) == 3

    assert (await flow.call("DELETE", removed)).status_code == 204

    assert [b["company"]["name"] for b in await flow.ok("GET", f"{flow.tender}/bids")] == [
        "Other Electricals"
    ]
    left = await flow.ok("GET", f"{flow.tender}/documents")
    assert [d["id"] for d in left] == [kept["id"]]
    for model in (CriterionResult, BidSignature, BidShortfall):
        assert list(await db_session.scalars(select(model))) == []
    assert test_storage.read(keys[uuid.UUID(kept["id"])])
    for gone in (_id(first), uuid.UUID(second["id"])):
        assert not test_storage.exists(keys[gone])
    # What the AI read is kept for the same file uploaded again; the audit log says what went
    saved = list(await db_session.scalars(select(SavedReading)))
    assert any(KEY in s.reading and s.reading.get("pages") for s in saved)
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "bid.deleted"))
    assert audit is not None and audit.before is not None
    assert audit.before["company"] == "Demo Electricals" and len(audit.before["files"]) == 2

    assert (await flow.call("DELETE", removed)).status_code == 404
    await flow.add_bid("BID-1", "Demo Electricals")  # the same bidder can be added again


async def test_who_may_remove_a_bidder_and_when(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    assert (await flow.call("DELETE", flow.bid, headers=evaluator)).status_code == 403
    bid = await db_session.get(Bid, _id(flow.bid))
    assert bid is not None
    for final in (BidStatus.QUALIFIED, BidStatus.DISQUALIFIED):
        bid.status = final
        await db_session.commit()
        assert (await flow.call("DELETE", flow.bid)).status_code == 409
    assert len(await flow.ok("GET", f"{flow.tender}/bids")) == 1
