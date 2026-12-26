"""Running the evaluation and summarising it.

`evaluate_bid` runs every criterion's rule for one bid and saves the answers. Officer
decisions are never overwritten: if a re-run changes the system's answer for a criterion the
officer already decided, the row is flagged `system_changed_since_decision` for a second look.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.criteria.rules import evaluate
from app.criteria.verification import verify
from app.models import (
    Bid,
    Criterion,
    CriterionResult,
    ResultStatus,
    Tender,
    TenderChecklist,
)
from app.modules.evaluation.bid_check import all_pages_seen, answers_for, uploads
from app.modules.evaluation.facts import bid_facts, checklist_tender_facts
from app.modules.tenders.facts import tender_facts

# Checks that only `verify` knows, against a confirmed checklist
SINGLE_BID_CHECKS = {"required_documents", "tender_fee", "earnest_money", "verified_experience"}


def needs_checklist(criteria: list[Criterion]) -> bool:
    """Were these criteria made for a checklist that is confirmed, and then checked bid by bid
    with `verify`? The others are checked the old way, all bids together, with `evaluate`."""
    return any(c.clause or c.check in SINGLE_BID_CHECKS for c in criteria)


class Overall(StrEnum):
    QUALIFIED = "QUALIFIED"  # every criterion MET
    DISQUALIFIED = "DISQUALIFIED"  # at least one NOT_MET
    CLARIFICATION_NEEDED = "CLARIFICATION_NEEDED"  # nothing NOT_MET, but something UNCLEAR
    NOT_EVALUATED = "NOT_EVALUATED"


@dataclass
class BidSummary:
    overall: Overall
    failing: list[str]  # criterion codes NOT_MET
    unclear: list[str]
    undecided: list[str]  # criteria the officer hasn't decided yet


async def criteria_of(
    session: AsyncSession,
    tender: Tender,
    checklist_id: UUID | None = None,
) -> list[Criterion]:
    query = (
        select(Criterion)
        .where(Criterion.tender_id == tender.id, Criterion.checklist_id == checklist_id)
        .order_by(Criterion.sort_order, Criterion.code)
    )
    return list(await session.scalars(query))


async def results_of(
    session: AsyncSession,
    bid: Bid,
    checklist_id: UUID | None = None,
) -> list[CriterionResult]:
    query = (
        select(CriterionResult)
        .join(Criterion)
        .where(CriterionResult.bid_id == bid.id, Criterion.checklist_id == checklist_id)
        .options(selectinload(CriterionResult.criterion))
        .order_by(Criterion.sort_order, Criterion.code)
    )
    return list(await session.scalars(query))


def _moved(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> bool:
    """Is the proof the officer saw gone? One more page, or other words for it, is not new."""

    def places(evidence: list[dict[str, Any]]) -> set[tuple[Any, Any]]:
        return {(e.get("document_id"), e.get("page")) for e in evidence}

    return bool(old or new) and places(old).isdisjoint(places(new))


async def evaluate_bid(
    session: AsyncSession,
    tender: Tender,
    bid: Bid,
    criteria: list[Criterion],
    *,
    checklist: TenderChecklist | None = None,
    documents_complete: bool = False,
    waiting: bool = False,
) -> list[CriterionResult]:
    """`waiting`: the AI's comparison has just been started and will run this again. Until then
    a decision about a requirement that only the AI can judge is left alone."""
    facts = await bid_facts(session, bid, reviewed=checklist is not None)
    checklist_id = checklist.id if checklist else None
    tender_values = tender_facts(tender) if checklist is None else checklist_tender_facts(checklist)
    low = get_settings().ai_low_confidence
    answers = await answers_for(session, bid, checklist)
    all_read = all_pages_seen(bid.ai_check or {})
    not_answered = set((bid.ai_check or {}).get("not_answered") or [])
    existing = {r.criterion_id: r for r in await results_of(session, bid, checklist_id)}
    now = datetime.now(UTC)

    present = {d.document_id for d in facts.documents}
    present |= {str(d.id) for d in await uploads(session, bid.id)} if waiting else set()
    for criterion in criteria:
        by_ai = criterion.check in (None, "required_documents")
        kept = existing.get(criterion.id)
        decided = kept is not None and kept.officer_status is not None
        if (
            waiting
            and by_ai
            and kept is not None
            and decided
            and all(str(e["document_id"]) in present for e in kept.evidence)
        ):
            continue
        outcome = (
            verify(
                criterion,
                tender_values,
                facts,
                documents_complete,
                low,
                answers.get(str(criterion.id)),
                all_read,
                str(criterion.id) in not_answered,
            )
            if checklist
            else evaluate(criterion.check, criterion.params, tender_values, facts, low)
        )
        row = existing.get(criterion.id)
        if row is None:
            row = CriterionResult(bid_id=bid.id, criterion_id=criterion.id)
            session.add(row)
        elif row.officer_status is not None and (
            row.system_status != outcome.status
            or (checklist is not None and by_ai and _moved(row.evidence, outcome.evidence))
            or (
                checklist is not None
                and not by_ai
                and (
                    row.evidence != outcome.evidence
                    or row.details != outcome.details
                    or row.system_reason != outcome.reason
                )
            )
        ):
            row.system_changed_since_decision = True
        row.system_status = outcome.status
        row.system_reason = outcome.reason
        row.details = outcome.details
        row.evidence = outcome.evidence
        row.evaluated_at = now
    await session.flush()
    return await results_of(session, bid, checklist_id)


def summarise(results: list[CriterionResult]) -> BidSummary:
    if not results:
        return BidSummary(Overall.NOT_EVALUATED, [], [], [])
    mandatory = [r for r in results if r.criterion.mandatory]
    failing = [r.criterion.code for r in mandatory if r.final_status is ResultStatus.NOT_MET]
    unclear = [r.criterion.code for r in mandatory if r.final_status is ResultStatus.UNCLEAR]
    undecided = [
        r.criterion.code
        for r in mandatory
        if r.officer_status is None
        or (r.criterion.checklist_id is not None and r.system_changed_since_decision)
    ]
    if failing:
        overall = Overall.DISQUALIFIED
    elif unclear:
        overall = Overall.CLARIFICATION_NEEDED
    else:
        overall = Overall.QUALIFIED
    return BidSummary(overall, failing, unclear, undecided)
