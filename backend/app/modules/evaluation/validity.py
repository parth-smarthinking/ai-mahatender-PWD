"""Is a bid's final technical result still current?"""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, String, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import (
    AuditLog,
    Bid,
    BidStatus,
    Criterion,
    CriterionResult,
    Document,
    Tender,
    TenderChecklist,
)
from app.modules.checklists.versions import active_checklist, is_source

FINALIZED = "bid.finalized"  # the audit entry of every final result
_REVISION = "1"  # of the formula below: raise it if the formula changes
FINAL_BID_STATUSES = frozenset({BidStatus.QUALIFIED, BidStatus.DISQUALIFIED})
REVERIFICATION_REQUIRED = "Re-verify bids whose documents or tender checklist changed"


def needing_review() -> Select[UUID]:
    """The ids of final bids whose single-bid verification is no longer current: the tender's
    papers changed, the bid's files changed, or a mandatory requirement of the confirmed
    checklist has no decision that still stands. Add conditions to narrow it (one tender, a
    department); it is one query for any number of tenders.

    A tender without a confirmed checklist was evaluated the old way, all bids together. That
    way knows no new verification, so its bids are never among them."""
    paper = aliased(Document)
    papers = (
        select(
            func.jsonb_agg(
                aggregate_order_by(
                    func.jsonb_build_object(
                        *("id", cast(paper.id, String), "filename", paper.original_filename),
                        *("sha256", paper.sha256, "doc_type", paper.doc_type),
                    ),
                    paper.id,
                )
            )
        )
        .where(is_source(paper), paper.tender_id == Bid.tender_id)
        .correlate(Bid)
        .scalar_subquery()
    )
    mandatory = select(Criterion.id).where(
        Criterion.checklist_id == TenderChecklist.id, Criterion.mandatory.is_(True)
    )
    decided = select(CriterionResult.id).where(
        CriterionResult.bid_id == Bid.id,
        CriterionResult.criterion_id == Criterion.id,
        CriterionResult.officer_status.is_not(None),
        CriterionResult.system_changed_since_decision.is_(False),
    )
    return (
        select(Bid.id)
        .join(
            TenderChecklist,
            (TenderChecklist.tender_id == Bid.tender_id) & TenderChecklist.superseded_at.is_(None),
        )
        .where(
            Bid.status.in_(FINAL_BID_STATUSES),
            or_(
                Bid.verification_dirty,
                TenderChecklist.sources != func.coalesce(papers, cast([], JSONB)),
                ~mandatory.correlate(TenderChecklist).exists(),
                mandatory.where(~decided.correlate(Bid, Criterion).exists())
                .correlate(TenderChecklist, Bid)
                .exists(),
            ),
        )
    )


async def final_decisions_needing_review(
    session: AsyncSession, tender: Tender, bids: list[Bid]
) -> set[UUID]:
    """Of these bids of one tender, the ones `needing_review` finds."""
    final = [bid.id for bid in bids if bid.status in FINAL_BID_STATUSES]
    if not final:
        return set()
    return set(await session.scalars(needing_review().where(Bid.id.in_(final))))


async def technical_revision(session: AsyncSession, tender: Tender, bids: list[Bid]) -> str:
    """A fingerprint of the technical results as they are now: the checklist, and for every bid
    its result, when it was finalised, the officer's decisions and the files behind them.

    A ranking keeps the revision it was made from. If the revision is another one later, the
    technical evaluation was done again, even when the same bids qualify."""
    checklist = await active_checklist(session, tender.id)
    checklist_id = checklist.id if checklist else None
    ids = [bid.id for bid in bids]
    kept: dict[UUID, dict[str, Any]] = {
        bid.id: {"status": bid.status.value, "finalized": [], "decisions": [], "files": []}
        for bid in bids
    }
    for entry in await session.scalars(_finalized(ids)):
        assert entry.entity_id is not None
        kept[entry.entity_id]["finalized"].append(str(entry.id))
    for row in await session.scalars(
        select(CriterionResult)
        .join(Criterion)
        .where(CriterionResult.bid_id.in_(ids), Criterion.checklist_id == checklist_id)
    ):
        decided = row.decided_at.astimezone(UTC).isoformat() if row.decided_at else None
        kept[row.bid_id]["decisions"].append(
            [str(row.criterion_id), row.final_status.value, decided]
        )
    if checklist is not None:  # without one, a later file never asks for a new verification
        for file in await session.scalars(select(Document).where(Document.bid_id.in_(ids))):
            assert file.bid_id is not None
            kept[file.bid_id]["files"].append(
                [file.sha256, file.doc_type, file.page_from, file.page_to, file.reviewed_facts]
            )
    for values in kept.values():
        for name in ("finalized", "decisions", "files"):
            values[name].sort(key=lambda v: json.dumps(v, sort_keys=True))
    everything = {
        "checklist": str(checklist_id),
        "bids": {str(bid_id): values for bid_id, values in kept.items()},
    }
    text = json.dumps(everything, sort_keys=True)
    return f"{_REVISION}:{hashlib.sha256(text.encode()).hexdigest()}"


async def technical_results_changed(
    session: AsyncSession, tender: Tender, bids: list[Bid], revision: str | None, since: datetime
) -> bool:
    """Was the technical evaluation done again since `revision` was taken, at `since`?

    Something saved before revisions were kept (or with an older formula) has none to compare.
    The audit log then says whether a bid was finalised after it."""
    if revision is not None and revision.startswith(f"{_REVISION}:"):
        return revision != await technical_revision(session, tender, bids)
    later = _finalized([bid.id for bid in bids]).where(AuditLog.created_at > since)
    return (await session.scalars(later.limit(1))).first() is not None


def _finalized(bid_ids: list[UUID]) -> Select[AuditLog]:
    return select(AuditLog).where(AuditLog.action == FINALIZED, AuditLog.entity_id.in_(bid_ids))
