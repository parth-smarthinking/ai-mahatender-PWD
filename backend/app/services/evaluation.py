"""Running the evaluation and summarising it.

`evaluate_bid` runs every criterion's rule for one bid and saves the answers. Officer
decisions are never overwritten: if a re-run changes the system's answer for a criterion the
officer already decided, the row is flagged `system_changed_since_decision` for a second look.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts, evaluate, same_firm, under_papers_name
from app.criteria.verification import verify
from app.models import (
    Bid,
    Criterion,
    CriterionResult,
    Document,
    DocumentStatus,
    ResultStatus,
    Tender,
    TenderChecklist,
)
from app.services.bid_check import all_pages_seen, answers_for, former_names, pan_cards, uploads
from app.services.criteria import tender_facts
from app.services.document_parts import MERGED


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


def _checked_facts(d: Document) -> DocFacts:
    """What the AI read, with the officer's own answers on top (those always win)."""
    usable = d.status is DocumentStatus.PROCESSED
    fields: dict[str, dict[str, Any]] = {}
    similar_work = None
    if usable:
        extracted = d.extracted or {}
        # If the officer says it is another kind of document, the AI's reading doesn't apply.
        if extracted.get("doc_type") == d.doc_type:
            fields.update(extracted.get("fields") or {})
        if d.doc_type == "work_completion_certificate":
            similar_work = extracted.get("similar_work")
            if "work_order_number" in fields:
                fields["work_reference"] = fields["work_order_number"]
        answers = d.reviewed_facts or {}
        page = answers.get("page")
        for name, value in {**(answers.get("fields") or {}), "reviewed_document": True}.items():
            fields[name] = {"value": value, "page": page, "confidence": 1.0}
    return DocFacts(
        str(d.id), d.original_filename, d.doc_type, fields, usable, similar_work=similar_work
    )


async def bid_facts(session: AsyncSession, bid: Bid, *, reviewed: bool = False) -> BidFacts:
    query = (
        select(Document)
        # a merged file is only the holder of the documents in it
        .where(Document.bid_id == bid.id, Document.doc_type.is_distinct_from(MERGED))
        .order_by(Document.created_at, Document.page_from)
    )
    documents = list(await session.scalars(query))
    facts = []
    for d in documents:
        if reviewed:
            facts.append(_checked_facts(d))
            continue
        extracted = d.extracted or {}
        facts.append(
            DocFacts(
                document_id=str(d.id),
                filename=d.original_filename,
                # what the AI recognised, falling back to the officer's label
                doc_type=extracted.get("doc_type") or d.doc_type,
                fields=extracted.get("fields") or {},
                read=bool(extracted.get("fields") or extracted.get("doc_type")),
                similar_work=extracted.get("similar_work"),
            )
        )
    files = await uploads(session, bid.id)
    for file in files:
        await session.refresh(file, ["page_notes"])
    facts += pan_cards(files, documents)
    found = BidFacts(company_name=bid.company.name, company_pan=bid.company.pan, documents=facts)
    low = get_settings().ai_low_confidence
    found.former_names = tuple(
        old for old, new in former_names(files) if same_firm(new, found, low)
    )
    return found


async def named_facts(
    session: AsyncSession, bid: Bid, facts: BidFacts, criteria: list[Criterion]
) -> BidFacts:
    """The facts under the name on the bidder's papers, where the entered name is on none of them.
    Only with a mandatory PAN check, which then asks the officer if it is the same firm: without
    it nobody would be asked, and another company's papers could pass."""
    if not any(c.check == "pan" and c.mandatory for c in criteria):
        return facts
    files = await uploads(session, bid.id)
    for file in files:
        await session.refresh(file, ["page_notes"])
    return under_papers_name(facts, get_settings().ai_low_confidence, former_names(files))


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


def checklist_tender_facts(checklist: TenderChecklist) -> TenderFacts:
    """The tender values a confirmed checklist was made with (they don't follow later edits)."""
    values = checklist.tender_values
    return TenderFacts(
        Decimal(values["estimated_cost"]),
        date.fromisoformat(values["bid_end"]) if values["bid_end"] else None,
        values["completion_months"],
        datetime.fromisoformat(values["closing_at"]) if values["closing_at"] else None,
        values.get("completion_days"),
    )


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
    if checklist is not None:
        facts = await named_facts(session, bid, facts, criteria)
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
