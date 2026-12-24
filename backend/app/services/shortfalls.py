"""Shortfall helpers shared by the API and the email job."""

import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bid,
    BidShortfall,
    Company,
    Criterion,
    CriterionResult,
    Department,
    Document,
    ResultStatus,
    Tender,
)
from app.schemas.shortfall import SuggestedItem
from app.services.checklists import active_checklist
from app.services.evaluation import results_of
from app.services.shortfall_email import LetterItem, ShortfallLetter

EMAIL_KIND = "shortfall.email"
STATUS = {ResultStatus.NOT_MET: "Missing or not met", ResultStatus.UNCLEAR: "Not verified"}
NOT_FOUND = "Not found in the submitted documents."
NOT_VERIFIED = "This could not be verified from the submitted documents."
NO_PROOF = "The payment could not be verified. Please send the payment receipt."
# Written for the officer, not for the bidder: what the AI saw, or doubts about it
_INTERNAL = re.compile(r"\bAI\b|\bnotes\b|\bcould be met\b|\bdoubtful\b|^check\b", re.IGNORECASE)
# The checker's own page labels, "(F1-P50, F1-P56)", and its remarks behind a reason
_LABEL = r"F\d+-P(\d+)(?:\.\.P?\d+)?"
_LABELS = re.compile(rf"\s*\(\s*{_LABEL}(?:\s*(?:,|;|and)\s*{_LABEL})*\s*\)")
_ONE_LABEL = re.compile(rf"(?:\bpages?\s+)?\b{_LABEL}", re.IGNORECASE)
_REMARK = re.compile(
    r"\s*\((?:the words that prove it could not be found|Check the figures: .*? is not right)\)"
)


def _payment_reason(result: CriterionResult) -> str:
    """Which part of a payment is not in order. No payment found, or not surely a good one:
    the receipt is asked for."""
    parts = {c["key"]: c for c in (result.details or {}).get("conditions") or []}
    if (parts.get("payment") or {}).get("ok") is not True:
        return NO_PROOF
    said = []
    amount, paid_by = parts.get("amount"), parts.get("paid_by")
    if amount and amount["ok"] is False:
        said.append(f"{amount['found']} was paid, but {amount['needed']} is required.")
    if paid_by and paid_by["ok"] is False:
        said.append(
            f"The payment was made on {paid_by['found']}, after the closing time "
            f"{paid_by['needed']}."
        )
    elif paid_by and paid_by["ok"] is None:  # the portal took it: the date was probably extended
        said.append(
            f"The payment was made on {paid_by['found']}, but the closing time in our record is "
            f"{paid_by['needed']}. Please send the notice if the closing date was extended."
        )
    return " ".join(said) or NO_PROOF


def reason_for_bidder(result: CriterionResult) -> str:
    """Why this is asked for, in words that can go to the bidder: the officer's own note, or
    the system's reason without what is meant for the officer. The officer can still edit it."""
    if note := (result.officer_note or "").strip():
        return note
    unknown = NOT_FOUND if result.final_status is ResultStatus.NOT_MET else NOT_VERIFIED
    if result.system_status not in STATUS:
        return unknown  # the system's reason says that all is fine
    if result.criterion.check in ("tender_fee", "earnest_money"):
        return _payment_reason(result)
    reason = _ONE_LABEL.sub(r"page \1", _LABELS.sub("", _REMARK.sub("", result.system_reason)))
    sentences = re.split(r"(?<=[.!?])\s+", reason.strip())
    # "No file found for: bid capacity statement. The AI saw something like it": something was
    # sent, so the bidder is not told that there is nothing
    if len(sentences) > 1 and any("AI saw" in sentence for sentence in sentences):
        return NOT_VERIFIED
    kept = " ".join(s for s in sentences if s and not _INTERNAL.search(s)).strip()
    return kept[:600] or unknown


async def suggested_items(session: AsyncSession, bid: Bid) -> list[SuggestedItem]:
    """The requirements that are not met or not clear now, the failed ones first."""
    checklist = await active_checklist(session, bid.tender_id)
    if checklist is None:
        return []
    results = [r for r in await results_of(session, bid, checklist.id) if r.final_status in STATUS]
    results.sort(key=lambda r: r.final_status is not ResultStatus.NOT_MET)
    return [
        SuggestedItem(
            criterion_id=r.criterion_id,
            name=r.criterion.title[:300],
            reason=reason_for_bidder(r),
            status=STATUS[r.final_status],
            ticked=r.system_status in STATUS or not r.system_changed_since_decision,
        )
        for r in results
    ]


def missing_names(missing: list[dict[str, Any]]) -> list[str]:
    return [str(item.get("name") or "").strip() for item in missing if item.get("name")]


async def letter_for(
    session: AsyncSession, bid: Bid, missing: list[dict[str, Any]], reply_by: Any
) -> ShortfallLetter:
    tender = await session.get(Tender, bid.tender_id)
    company = await session.get(Company, bid.company_id)
    assert tender is not None and company is not None
    department = await session.get(Department, tender.department_id)
    ids = [uuid.UUID(str(item["criterion_id"])) for item in missing if item.get("criterion_id")]
    rows = await session.execute(
        select(Criterion, CriterionResult)
        .outerjoin(
            CriterionResult,
            (CriterionResult.criterion_id == Criterion.id) & (CriterionResult.bid_id == bid.id),
        )
        .where(Criterion.id.in_(ids), Criterion.tender_id == tender.id)
    )
    known = {str(criterion.id): (criterion, result) for criterion, result in rows}

    def item_of(item: dict[str, Any]) -> LetterItem:
        criterion, result = known.get(str(item.get("criterion_id")), (None, None))
        return LetterItem(
            name=str(item["name"]).strip(),
            reason=str(item.get("reason") or "").strip(),
            status=STATUS.get(result.final_status, "") if result else "",
            tender_page=((criterion.clause or {}).get("page")) if criterion else None,
        )

    return ShortfallLetter(
        bidder=company.name,
        tender_ref=tender.reference_no,
        tender_title=tender.title,
        missing=[item_of(item) for item in missing if str(item.get("name") or "").strip()],
        reply_by=reply_by,
        office=department.name if department is not None else "",
    )


async def shortfall_of(session: AsyncSession, bid_id: uuid.UUID) -> BidShortfall | None:
    return await session.scalar(select(BidShortfall).where(BidShortfall.bid_id == bid_id))


async def remaining_documents(session: AsyncSession, shortfall: BidShortfall) -> list[Document]:
    """Files uploaded to the bid after the shortfall was sent: the remaining documents."""
    rows = await session.scalars(
        select(Document)
        .where(
            Document.bid_id == shortfall.bid_id,
            Document.part_of.is_(None),
            Document.created_at >= shortfall.created_at,
        )
        .order_by(Document.created_at)
    )
    return list(rows)
