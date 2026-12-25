"""The evaluation assistant.

POST /api/v1/tenders/{id}/evaluation/start                       lock criteria, evaluate all
POST /api/v1/tenders/{id}/evaluation/rerun                       re-evaluate (e.g. new uploads)
GET  /api/v1/tenders/{id}/evaluation                             matrix: bids x criteria
POST /api/v1/tenders/{id}/bids/{bid}/evaluation/confirm          confirm checklist, verify
POST /api/v1/tenders/{id}/bids/{bid}/evaluation/run              verify this bid again
GET  /api/v1/tenders/{id}/bids/{bid}/evaluation                  one bid, with reasons, evidence
PUT  /api/v1/tenders/{id}/bids/{bid}/evaluation/{criterion}      officer decides one criterion
POST /api/v1/tenders/{id}/bids/{bid}/evaluation/accept-all       accept all clear system answers
POST /api/v1/tenders/{id}/bids/{bid}/evaluation/finalize         set the bid's result

The system suggests, the officer decides. Every decision and every finalisation is audited.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.llm import LLMClient, get_bidder_llm, get_llm
from app.ai.similar_work import judge_similar_works
from app.api.deps import require_roles
from app.core.db import SessionDep
from app.criteria.areas import area_of
from app.criteria.checks import validate_params
from app.criteria.verification import READ_AS
from app.models import (
    Bid,
    BidStatus,
    Criterion,
    CriterionResult,
    Document,
    DocumentStatus,
    Job,
    ResultStatus,
    Tender,
    TenderChecklist,
    TenderStatus,
    User,
    UserRole,
)
from app.schemas.evaluation import (
    AcceptAll,
    AICheck,
    BidEvaluation,
    ConfirmAndVerify,
    Decision,
    PassTogether,
    ResultRead,
    TenderEvaluation,
    VerificationRun,
)
from app.schemas.progress import BidProgress
from app.services import bid_check, checklist_ahead
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit
from app.services.checklists import (
    active_checklist,
    confirm_version,
    draft_criteria,
    lock_tender,
    require_current_checklist,
    snapshot,
)
from app.services.document_upload import is_pending
from app.services.evaluation import (
    Overall,
    bid_facts,
    criteria_of,
    evaluate_bid,
    results_of,
    summarise,
)
from app.services.jobs import JobQueue, get_job_queue
from app.services.progress import bid_progress

router = APIRouter(tags=["evaluation"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
LLMDep = Annotated[LLMClient | None, Depends(get_bidder_llm)]  # None when AI is off for bidders
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]

STARTABLE = {TenderStatus.DRAFT, TenderStatus.PUBLISHED, TenderStatus.BID_CLOSED}
OPEN_BID = {
    BidStatus.SUBMITTED,
    BidStatus.UNDER_EVALUATION,
    BidStatus.CLARIFICATION_REQUESTED,
    BidStatus.SHORTFALL,
}
SINGLE_BID_CHECKS = {"required_documents", "tender_fee", "earnest_money", "verified_experience"}
FINAL_TO_BID = {
    Overall.QUALIFIED: BidStatus.QUALIFIED,
    Overall.DISQUALIFIED: BidStatus.DISQUALIFIED,
    Overall.CLARIFICATION_NEEDED: BidStatus.CLARIFICATION_REQUESTED,
}


async def _bids(session: AsyncSession, tender: Tender) -> list[Bid]:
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


def _result(r: CriterionResult) -> ResultRead:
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


async def _with_values(
    session: AsyncSession, bid: Bid, view: BidEvaluation, reviewed: bool
) -> None:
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


def _bid_view(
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
        results=[_result(r) for r in results],
    )


async def _ai_check(session: AsyncSession, bid: Bid, checklist: TenderChecklist | None) -> AICheck:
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


async def _tender_view(session: AsyncSession, tender: Tender) -> TenderEvaluation:
    checklist = await active_checklist(session, tender.id)
    checklist_id = checklist.id if checklist else None
    criteria = await criteria_of(session, tender, checklist_id)
    bids = [
        _bid_view(b, await results_of(session, b, checklist_id), checklist)
        for b in await _bids(session, tender)
    ]
    return TenderEvaluation(
        tender_id=tender.id,
        tender_status=tender.status.value,
        criteria=[c.code for c in criteria],
        bids=bids,
    )


async def _run(session: AsyncSession, tender: Tender, llm: LLMClient | None) -> int:
    criteria = await criteria_of(session, tender)
    bids = await _bids(session, tender)
    # AI first (only questions not answered before), then the rules read its answers.
    await judge_similar_works(session, llm, criteria, [await bid_facts(session, b) for b in bids])
    for bid in bids:
        if bid.status is BidStatus.SUBMITTED:
            bid.status = BidStatus.UNDER_EVALUATION
        await evaluate_bid(session, tender, bid, criteria)
    return len(bids)


async def _bid_under_evaluation(
    session: AsyncSession, user: User, tender_id: uuid.UUID, bid_id: uuid.UUID
) -> tuple[Tender, Bid, TenderChecklist | None]:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    checklist = await active_checklist(session, tender.id)
    if checklist is None and tender.status is not TenderStatus.UNDER_EVALUATION:
        raise HTTPException(status.HTTP_409_CONFLICT, "The tender is not under evaluation")
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status not in OPEN_BID:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This bid is already {bid.status.value}")
    if checklist:
        if user.role is UserRole.EVALUATOR:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "A tender officer must decide this bid")
        await require_current_checklist(session, tender, checklist)
        if bid.verification_dirty:
            raise HTTPException(status.HTTP_409_CONFLICT, "Run verification for the updated files")
        if await bid_check.is_running(session, bid):
            raise HTTPException(status.HTTP_409_CONFLICT, "Wait until the AI has finished checking")
    await session.refresh(bid, attribute_names=["company"])
    return tender, bid, checklist


# --- running ------------------------------------------------------------------------------


@router.post("/tenders/{tender_id}/evaluation/start", response_model=TenderEvaluation)
async def start(
    tender_id: uuid.UUID, session: SessionDep, user: Officer, llm: LLMDep
) -> TenderEvaluation:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    if await active_checklist(session, tender.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Verify a single bidder from the tender")
    if tender.status not in STARTABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Tender is already {tender.status.value}")
    criteria = await criteria_of(session, tender)
    if any(c.clause or c.check in SINGLE_BID_CHECKS for c in criteria):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Confirm the checklist, then verify a single bidder",
        )
    if not criteria:
        raise HTTPException(status.HTTP_409_CONFLICT, "Add criteria before starting evaluation")
    if not await _bids(session, tender):
        raise HTTPException(status.HTTP_409_CONFLICT, "There are no bids to evaluate")

    tender.status = TenderStatus.UNDER_EVALUATION  # from now on criteria are locked
    count = await _run(session, tender, llm)
    record_audit(
        session,
        action="evaluation.started",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={"bids": count},
    )
    await session.commit()
    return await _tender_view(session, tender)


@router.post("/tenders/{tender_id}/evaluation/rerun", response_model=TenderEvaluation)
async def rerun(
    tender_id: uuid.UUID, session: SessionDep, user: Officer, llm: LLMDep
) -> TenderEvaluation:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    if await active_checklist(session, tender.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Verify a single bidder from the tender")
    if tender.status is not TenderStatus.UNDER_EVALUATION:
        raise HTTPException(status.HTTP_409_CONFLICT, "The tender is not under evaluation")
    count = await _run(session, tender, llm)
    record_audit(
        session,
        action="evaluation.rerun",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={"bids": count},
    )
    await session.commit()
    return await _tender_view(session, tender)


# --- reading ------------------------------------------------------------------------------


@router.get("/tenders/{tender_id}/evaluation", response_model=TenderEvaluation)
async def tender_evaluation(
    tender_id: uuid.UUID, session: SessionDep, user: Staff
) -> TenderEvaluation:
    return await _tender_view(session, await get_tender_for(session, user, tender_id))


@router.get("/tenders/{tender_id}/bids/{bid_id}/evaluation", response_model=BidEvaluation)
async def bid_evaluation(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff, llm: LLMDep
) -> BidEvaluation:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, attribute_names=["company"])
    checklist = await active_checklist(session, tender_id)
    results = await results_of(session, bid, checklist.id if checklist else None)
    view = _bid_view(bid, results, checklist)
    await _with_values(session, bid, view, reviewed=checklist is not None)
    view.bidder_ai = llm is not None
    view.ai_check = await _ai_check(session, bid, checklist)
    return view


@router.get("/tenders/{tender_id}/bids/{bid_id}/progress", response_model=BidProgress)
async def progress(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> BidProgress:
    """The live checklist while this bidder's files are read and checked."""
    tender = await get_tender_for(session, user, tender_id)
    return await bid_progress(session, tender, await get_bid_for(session, user, tender_id, bid_id))


async def _lock_bid(
    session: AsyncSession, user: User, tender_id: uuid.UUID, bid_id: uuid.UUID
) -> tuple[Tender, Bid]:
    """The tender and bid, locked, after checking the bid's files are ready to verify."""
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if tender.status in (TenderStatus.CANCELLED, TenderStatus.AWARDED) or (
        bid.status is BidStatus.WITHDRAWN
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid cannot be verified")
    documents = list(await session.scalars(select(Document).where(Document.bid_id == bid.id)))
    if not documents:
        raise HTTPException(status.HTTP_409_CONFLICT, "Upload at least one bidder document")
    if any(is_pending(document) for document in documents):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Wait for all bidder files to finish checking"
        )
    if any(d.doc_type is None and d.status is DocumentStatus.PROCESSED for d in documents):
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose the type of every file")
    await session.refresh(bid, attribute_names=["company"])
    return tender, bid


async def _verify_bid(
    session: AsyncSession,
    user: User,
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    llm: LLMClient | None,
    queue: JobQueue,
) -> BidEvaluation:
    tender = await get_tender_for(session, user, tender_id)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, attribute_names=["company"])
    checklist = await require_current_checklist(
        session, tender, await active_checklist(session, tender.id)
    )
    criteria = await criteria_of(session, tender, checklist.id)
    # The AI's "is this similar work?" can take seconds, so it is asked before locking.
    # Answers are kept on the document; a document already answered is not asked again.
    await judge_similar_works(
        session, llm, criteria, [await bid_facts(session, bid, reviewed=True)]
    )
    await session.commit()

    tender, bid = await _lock_bid(session, user, tender_id, bid_id)
    checklist = await require_current_checklist(
        session, tender, await active_checklist(session, tender.id)
    )
    criteria = await criteria_of(session, tender, checklist.id)
    if bid.status in (BidStatus.QUALIFIED, BidStatus.DISQUALIFIED) and not bid.verification_dirty:
        previous = await results_of(session, bid, checklist.id)
        if previous:
            return _bid_view(bid, previous, checklist)
    # The AI compares the whole file with the checklist in the background, once.
    job = await bid_check.start(session, bid, checklist) if llm is not None else None
    results = await evaluate_bid(
        session,
        tender,
        bid,
        criteria,
        checklist=checklist,
        documents_complete=True,
        waiting=job is not None,
    )
    if bid.status is not BidStatus.SHORTFALL:  # a shortfall stays open until it is verified
        bid.status = BidStatus.UNDER_EVALUATION
    bid.verification_dirty = False
    record_audit(
        session,
        action="bid.verification_run",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        after={"checklist_version": checklist.version, "ai_check": job is not None},
    )
    await session.commit()
    if job is not None:
        queue.enqueue(job.id)
    return _bid_view(bid, results, checklist)


@router.post("/tenders/{tender_id}/bids/{bid_id}/evaluation/confirm", response_model=BidEvaluation)
async def confirm_and_verify(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ConfirmAndVerify,
    session: SessionDep,
    user: Officer,
    llm: LLMDep,
    tender_llm: Annotated[LLMClient | None, Depends(get_llm)],
    queue: QueueDep,
) -> BidEvaluation:
    """The officer confirms the checklist they see; this bid is then verified against it."""
    tender, _ = await _lock_bid(session, user, tender_id, bid_id)
    if tender.status not in STARTABLE:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"The checklist can't change: {tender.status.value}"
        )
    if tender_llm is not None:
        await checklist_ahead.require_full(session, tender, queue)
    draft = {criterion.id: criterion for criterion in await draft_criteria(session, tender)}
    shown = {item.id: item for item in body.items}
    if shown.keys() != draft.keys():
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The checklist was changed by someone else. Check it again."
        )
    for criterion_id, criterion in draft.items():
        values = shown[criterion_id].params
        if not values:
            continue
        params = {**criterion.params, **values}
        if problems := validate_params(criterion.check, params):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{criterion.title}: {'; '.join(problems)}"
            )
        if params != criterion.params:
            before = snapshot(criterion)
            criterion.params = params
            record_audit(
                session,
                action="criterion.updated",
                entity_type="criterion",
                entity_id=criterion.id,
                actor=user,
                before=before,
                after=snapshot(criterion),
            )
    await confirm_version(session, tender, user, body.bid_submission_end)
    await session.commit()
    return await _verify_bid(session, user, tender_id, bid_id, llm, queue)


@router.post("/tenders/{tender_id}/bids/{bid_id}/evaluation/run", response_model=BidEvaluation)
async def run_verification(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: VerificationRun,
    session: SessionDep,
    user: Officer,
    llm: LLMDep,
    queue: QueueDep,
) -> BidEvaluation:
    """Verify again with the confirmed checklist, e.g. after the officer answered a question."""
    if not body.documents_complete:
        raise HTTPException(status.HTTP_409_CONFLICT, "Confirm that you have finished uploading")
    await _lock_bid(session, user, tender_id, bid_id)  # fail early, before asking the AI
    return await _verify_bid(session, user, tender_id, bid_id, llm, queue)


# --- deciding -----------------------------------------------------------------------------


@router.put(
    "/tenders/{tender_id}/bids/{bid_id}/evaluation/{criterion_id}", response_model=ResultRead
)
async def decide(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    criterion_id: uuid.UUID,
    body: Decision,
    session: SessionDep,
    user: Staff,
) -> ResultRead:
    _, bid, checklist = await _bid_under_evaluation(session, user, tender_id, bid_id)
    if checklist is None and body.status is ResultStatus.NOT_APPLICABLE:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Select an applicable status")
    results = await results_of(session, bid, checklist.id if checklist else None)
    row = next((r for r in results if r.criterion_id == criterion_id), None)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No result for this criterion")
    note = (body.note or "").strip() or None
    if body.status is not row.system_status and (note is None or len(note) < 10):
        # Overriding the system must be explained: this is what a vigilance review reads.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "A note of at least 10 characters is required when your decision differs from "
            "the system's",
        )

    before = {
        "officer_status": row.officer_status.value if row.officer_status else None,
        "officer_note": row.officer_note,
    }
    row.officer_status = body.status
    row.officer_note = note
    row.decided_by_id = user.id
    row.decided_at = datetime.now(UTC)
    row.system_changed_since_decision = False
    record_audit(
        session,
        action="evaluation.decided",
        entity_type="criterion_result",
        entity_id=row.id,
        actor=user,
        before=before,
        after={
            "bid_id": str(bid.id),
            "criterion": row.criterion.code,
            "system_status": row.system_status.value,
            "officer_status": body.status.value,
            "officer_note": note,
        },
    )
    await session.commit()
    return _result(row)


@router.post(
    "/tenders/{tender_id}/bids/{bid_id}/evaluation/accept-all", response_model=BidEvaluation
)
async def accept_all(
    tender_id: uuid.UUID, bid_id: uuid.UUID, body: AcceptAll, session: SessionDep, user: Staff
) -> BidEvaluation:
    """Accept every clear system answer that is not decided yet. UNCLEAR ones are left for the
    officer: they always need a person to look at the document. With a confirmed checklist a
    fail is left too: nobody is rejected by one click for everything."""
    _, bid, checklist = await _bid_under_evaluation(session, user, tender_id, bid_id)
    results = await results_of(session, bid, checklist.id if checklist else None)
    accepted = []
    now = datetime.now(UTC)
    left = {ResultStatus.UNCLEAR, ResultStatus.NOT_MET} if checklist else {ResultStatus.UNCLEAR}
    for row in results:
        if row.officer_status is None and row.system_status not in left:
            row.officer_status = row.system_status
            row.officer_note = body.note
            row.decided_by_id = user.id
            row.decided_at = now
            accepted.append(row.criterion.code)
    if accepted:
        record_audit(
            session,
            action="evaluation.accepted_system",
            entity_type="bid",
            entity_id=bid.id,
            actor=user,
            after={"criteria": accepted, "note": body.note},
        )
    await session.commit()
    return _bid_view(bid, results, checklist)


@router.post(
    "/tenders/{tender_id}/bids/{bid_id}/evaluation/pass-together", response_model=BidEvaluation
)
async def pass_together(
    tender_id: uuid.UUID, bid_id: uuid.UUID, body: PassTogether, session: SessionDep, user: Staff
) -> BidEvaluation:
    """Pass several open items at once, with one reason for those the system did not pass. All
    or none. A fail is never among them: it is overruled one by one. Each item gets the same
    audit entry as a decision made by itself."""
    _, bid, checklist = await _bid_under_evaluation(session, user, tender_id, bid_id)
    results = await results_of(session, bid, checklist.id if checklist else None)
    wanted = set(body.criteria)
    rows = [r for r in results if r.criterion_id in wanted]
    if len(rows) != len(wanted) or any(
        r.officer_status is not None and not r.system_changed_since_decision for r in rows
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "The results have changed. Look again.")
    if failing := [r.criterion.code for r in rows if r.system_status is ResultStatus.NOT_MET]:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Failed items are decided one by one: {', '.join(failing)}",
        )
    note = (body.note or "").strip() or None
    # An item the system passes needs no reason, unless the officer once said something else.
    overruled = {
        r.id
        for r in rows
        if r.system_status is ResultStatus.UNCLEAR or r.officer_status is not None
    }
    if overruled and (note is None or len(note) < 10):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "A reason of at least 10 characters is required"
        )
    now = datetime.now(UTC)
    for row in rows:
        before = {
            "officer_status": row.officer_status.value if row.officer_status else None,
            "officer_note": row.officer_note,
        }
        passed = row.system_status is not ResultStatus.NOT_APPLICABLE
        row.officer_status = ResultStatus.MET if passed else ResultStatus.NOT_APPLICABLE
        row.officer_note = note if row.id in overruled else None
        row.decided_by_id = user.id
        row.decided_at = now
        row.system_changed_since_decision = False
        record_audit(
            session,
            action="evaluation.decided",
            entity_type="criterion_result",
            entity_id=row.id,
            actor=user,
            before=before,
            after={
                "bid_id": str(bid.id),
                "criterion": row.criterion.code,
                "system_status": row.system_status.value,
                "officer_status": row.officer_status.value,
                "officer_note": row.officer_note,
                "together_with": len(rows) - 1,
            },
        )
    await session.commit()
    return _bid_view(bid, results, checklist)


@router.post("/tenders/{tender_id}/bids/{bid_id}/evaluation/finalize", response_model=BidEvaluation)
async def finalize(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Officer
) -> BidEvaluation:
    tender, bid, checklist = await _bid_under_evaluation(session, user, tender_id, bid_id)
    results = await results_of(session, bid, checklist.id if checklist else None)
    if not results:
        raise HTTPException(status.HTTP_409_CONFLICT, "Run verification first")
    summary = summarise(results)
    if summary.undecided:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The officer has not decided: {', '.join(summary.undecided)}",
        )
    if bid.status is BidStatus.SHORTFALL:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Verify the remaining documents of the shortfall first"
        )
    before = bid.status.value
    bid.status = FINAL_TO_BID[summary.overall]
    record_audit(
        session,
        action="bid.finalized",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={"status": before},
        after={"status": bid.status.value, "failing": summary.failing, "unclear": summary.unclear},
    )
    # When every bid has a final result (and none awaits clarification), the tender is done.
    if checklist is None:
        open_bids = [b for b in await _bids(session, tender) if b.status in OPEN_BID]
        if not open_bids:
            tender.status = TenderStatus.EVALUATED
    await session.commit()
    return _bid_view(bid, results, checklist)
