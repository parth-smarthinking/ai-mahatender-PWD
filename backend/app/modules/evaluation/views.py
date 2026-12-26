"""What the evaluation screens show. Reads only."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.criteria.areas import area_of
from app.criteria.verification import READ_AS
from app.models import (
    Bid,
    BidStatus,
    Criterion,
    CriterionResult,
    DocumentStatus,
    Job,
    Tender,
    TenderChecklist,
)
from app.modules.checklists.versions import (
    active_checklist,
)
from app.modules.evaluation import bid_check
from app.modules.evaluation.facts import bid_facts
from app.modules.evaluation.results import criteria_of, results_of, summarise
from app.modules.evaluation.schemas import (
    AICheck,
    BidEvaluation,
    ResultRead,
    TenderEvaluation,
)


async def bids_of(session: AsyncSession, tender: Tender) -> list[Bid]:
    query = (
        select(Bid)
        .where(Bid.tender_id == tender.id, Bid.status != BidStatus.WITHDRAWN)
        .options(selectinload(Bid.company))
        .order_by(Bid.created_at)
    )
    return list(await session.scalars(query))


def _clause_quote(c: Criterion) -> str | None:
    seen, clause = c.nit_evidence or {}, c.clause or {}
    same = all(str(seen.get(k)) == str(clause.get(k)) for k in ("document_id", "page"))
    return seen.get("quote") if clause and same else None


def result_view(r: CriterionResult) -> ResultRead:
    return ResultRead(
        criterion_id=r.criterion_id,
        area=area_of(
            r.criterion.check,
            r.criterion.evidence_doc_types,
            r.criterion.title,
            r.criterion.nit_evidence,
        ),
        mandatory=r.criterion.mandatory,
        code=r.criterion.code,
        title=r.criterion.title,
        check=r.criterion.check,
        clause=r.criterion.clause,
        clause_quote=_clause_quote(r.criterion),
        final_status=r.final_status,
        system_status=r.system_status,
        system_reason=r.system_reason,
        details=r.details,
        evidence=r.evidence,
        officer_status=r.officer_status,
        officer_note=r.officer_note,
        decided_by_id=r.decided_by_id,
        decided_at=r.decided_at,
        system_changed_since_decision=r.system_changed_since_decision,
        evaluated_at=r.evaluated_at,
    )


async def with_values(session: AsyncSession, bid: Bid, view: BidEvaluation, reviewed: bool) -> None:
    """Put the value that was checked beside its page, and what the AI read (with its page)
    beside each open question. Not saved with the result: a new form of the saved evidence
    would look like a changed result."""
    facts = await bid_facts(session, bid, reviewed=reviewed)
    fields = {d.document_id: d.fields for d in facts.documents}
    for result in view.results:
        result.evidence = [
            {**e, "value": fields.get(str(e["document_id"]), {}).get(e["field"], {}).get("value")}
            for e in result.evidence
        ]
        if questions := result.details.get("questions"):
            asked = []
            for q in questions:
                fact = fields.get(str(q["document_id"]), {}).get(
                    READ_AS.get(q["field"], q["field"])
                )
                asked.append({**q, **{k: (fact or {}).get(k) for k in ("value", "page", "quote")}})
            result.details = {**result.details, "questions": asked}


def bid_view(
    bid: Bid,
    results: list[CriterionResult],
    checklist: TenderChecklist | None = None,
) -> BidEvaluation:
    summary = summarise(results)
    return BidEvaluation(
        bid_id=bid.id,
        company=bid.company.name,
        official_bid_id=bid.official_bid_id,
        checklist_version=checklist.version if checklist else None,
        verification_dirty=bool(checklist and bid.verification_dirty),
        bid_status=bid.status,
        suggested=summary.overall,
        failing=summary.failing,
        unclear=summary.unclear,
        undecided=summary.undecided,
        results=[result_view(r) for r in results],
    )


async def ai_check_view(
    session: AsyncSession, bid: Bid, checklist: TenderChecklist | None
) -> AICheck:
    files = await bid_check.uploads(session, bid.id)
    running = await bid_check.is_running(session, bid)
    check = bid.ai_check or {}
    if not running and not bid_check.is_for(bid, checklist, files):
        check = {}
    status_now = str(check.get("status", "none"))
    if status_now in ("queued", "reading") and not running:
        status_now = "failed"  # the worker stopped
    progress = 0
    if running and (job := await session.get(Job, uuid.UUID(check["job"]))):
        progress = job.progress
    to_read = 0
    if status_now != "done":
        for document in files:
            await session.refresh(document, ["page_notes"])
            notes = document.page_notes or {}
            if document.status is DocumentStatus.PROCESSED and (
                notes.get("sha256") != document.sha256
            ):
                to_read += int(document.quality.get("pages") or 1)
    return AICheck(
        status=status_now,
        running=running,
        progress=progress,
        pages=int(check.get("pages") or 0),
        to_read=to_read,
        unread=check.get("unread") or [],
        information=check.get("information") or {},
    )


async def tender_view(session: AsyncSession, tender: Tender) -> TenderEvaluation:
    checklist = await active_checklist(session, tender.id)
    checklist_id = checklist.id if checklist else None
    criteria = await criteria_of(session, tender, checklist_id)
    bids = [
        bid_view(b, await results_of(session, b, checklist_id), checklist)
        for b in await bids_of(session, tender)
    ]
    return TenderEvaluation(
        tender_id=tender.id,
        tender_status=tender.status.value,
        criteria=[c.code for c in criteria],
        bids=bids,
    )
