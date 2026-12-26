"""What the technical evaluation report says: the tender, each bidder's result, and why.

The report is made fresh on every request and downloaded; it is not stored.

Only finished decisions are reported, in plain words. Never a price: Envelope No. 2 is still
sealed when this report is made. Never the AI's own wording either: the report gives the
officer's note where there is one, otherwise the system's reason without the sentences that
describe what the AI saw (the officer, not the AI, decides).
"""

import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Bid, BidStatus, CriterionResult, ResultStatus, Tender
from app.modules.checklists.versions import active_checklist
from app.modules.evaluation.results import results_of
from app.modules.evaluation.validity import REVERIFICATION_REQUIRED, final_decisions_needing_review

QUALIFIED = "Qualified"
NOT_QUALIFIED = "Not qualified"
PENDING = "Pending"

PENDING_REASON = {
    BidStatus.SHORTFALL: "Documents asked for under shortfall; awaited",
    BidStatus.CLARIFICATION_REQUESTED: "Clarification awaited",
}
MAX_REASON = 300  # characters per failed requirement

_AI_SENTENCE = re.compile(r"\bAI\b")


@dataclass
class ReportBid:
    bid_id: uuid.UUID
    company: str
    official_bid_id: str | None
    status: BidStatus
    result: str  # QUALIFIED, NOT_QUALIFIED or PENDING
    reason: str


@dataclass
class Signatory:
    role: str
    name: str
    designation: str


@dataclass
class ReportData:
    reference_no: str
    name_of_work: str
    office: str
    estimated_cost: Decimal
    envelope_opened_on: date | None
    place: str | None
    generated_at: datetime
    bids: list[ReportBid]
    signatories: list[Signatory] = field(default_factory=list)

    @property
    def final(self) -> bool:
        """Every bidder has a final result; otherwise the report is only a draft."""
        return all(b.result != PENDING for b in self.bids)


def _plain(reason: str) -> str:
    """The system's reason without the sentences about what the AI saw."""
    sentences = re.split(r"(?<=[.!?])\s+", reason.strip())
    kept = [s for s in sentences if s and not _AI_SENTENCE.search(s)]
    return " ".join(kept).strip()


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_REASON else text[: MAX_REASON - 1].rstrip() + "…"


def _why_not_met(result: CriterionResult) -> str:
    title = result.criterion.title.strip()
    note = (result.officer_note or "").strip()
    reason = note or _plain(result.system_reason)
    return _short(f"{title}: {reason}" if reason else title)


def _reason(bid: Bid, results: list[CriterionResult]) -> tuple[str, str]:
    """(result, reason) for one bid, from its final status and its failed requirements."""
    if bid.status is BidStatus.QUALIFIED:
        return QUALIFIED, ""
    if bid.status is BidStatus.DISQUALIFIED:
        failed = [
            _why_not_met(r)
            for r in results
            if r.criterion.mandatory and r.final_status is ResultStatus.NOT_MET
        ]
        return NOT_QUALIFIED, "; ".join(failed) or "Did not meet the tender requirements"
    return PENDING, PENDING_REASON.get(bid.status, "Evaluation not complete")


async def report_bids(session: AsyncSession, tender: Tender) -> list[ReportBid]:
    """Each bid's result and reason, in the order the bids were added."""
    checklist = await active_checklist(session, tender.id)
    checklist_id = checklist.id if checklist else None
    bids = (
        await session.scalars(
            select(Bid)
            .where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
            .options(selectinload(Bid.company))
            .order_by(Bid.created_at)
        )
    ).all()
    needing_review = await final_decisions_needing_review(session, tender, list(bids))
    rows = []
    for bid in bids:
        if bid.id in needing_review:
            result, reason = PENDING, REVERIFICATION_REQUIRED
        else:
            result, reason = _reason(bid, await results_of(session, bid, checklist_id))
        rows.append(
            ReportBid(
                bid_id=bid.id,
                company=bid.company.name,
                official_bid_id=bid.official_bid_id,
                status=bid.status,
                result=result,
                reason=reason,
            )
        )
    return rows
