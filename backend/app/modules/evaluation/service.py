"""Running the technical evaluation, the officer's decisions and the final result."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Forbidden, Invalid, NotFound
from app.criteria.checks import validate_params
from app.infrastructure.ai.llm import LLMClient
from app.models import (
    Bid,
    BidStatus,
    Document,
    DocumentStatus,
    ResultStatus,
    Tender,
    TenderChecklist,
    TenderStatus,
    User,
    UserRole,
)
from app.modules.checklists.versions import (
    active_checklist,
    confirm_version,
    draft_criteria,
    require_current_checklist,
    snapshot,
)
from app.modules.documents.upload import is_pending
from app.modules.evaluation import bid_check
from app.modules.evaluation.facts import bid_facts
from app.modules.evaluation.progress import bid_progress
from app.modules.evaluation.progress_schemas import BidProgress
from app.modules.evaluation.results import Overall, criteria_of, evaluate_bid, results_of, summarise
from app.modules.evaluation.schemas import (
    AcceptAll,
    BidEvaluation,
    ConfirmAndVerify,
    Decision,
    ResultRead,
    TenderEvaluation,
    VerificationRun,
)
from app.modules.evaluation.validity import FINALIZED
from app.modules.evaluation.views import (
    ai_check_view,
    bid_view,
    bids_of,
    result_view,
    tender_view,
    with_values,
)
from app.modules.jobs.service import JobQueue
from app.modules.tenders.locking import lock_tender
from app.pipelines.similar_work import judge_similar_works
from app.services.access import get_bid_for, get_tender_for
from app.services.audit import record_audit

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


async def _run(session: AsyncSession, tender: Tender, llm: LLMClient | None) -> int:
    criteria = await criteria_of(session, tender)
    bids = await bids_of(session, tender)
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
        raise Conflict("The tender is not under evaluation")
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status not in OPEN_BID:
        raise Conflict(f"This bid is already {bid.status.value}")
    if checklist:
        if user.role is UserRole.EVALUATOR:
            raise Forbidden("A tender officer must decide this bid")
        await require_current_checklist(session, tender, checklist)
        if bid.verification_dirty:
            raise Conflict("Run verification for the updated files")
        if await bid_check.is_running(session, bid):
            raise Conflict("Wait until the AI has finished checking")
    await session.refresh(bid, attribute_names=["company"])
    return tender, bid, checklist


async def start(
    tender_id: uuid.UUID, session: AsyncSession, user: User, llm: LLMClient | None
) -> TenderEvaluation:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    if await active_checklist(session, tender.id):
        raise Conflict("Verify a single bidder from the tender")
    if tender.status not in STARTABLE:
        raise Conflict(f"Tender is already {tender.status.value}")
    criteria = await criteria_of(session, tender)
    if any(c.clause or c.check in SINGLE_BID_CHECKS for c in criteria):
        raise Conflict(
            "Confirm the checklist, then verify a single bidder",
        )
    if not criteria:
        raise Conflict("Add criteria before starting evaluation")
    if not await bids_of(session, tender):
        raise Conflict("There are no bids to evaluate")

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
    return await tender_view(session, tender)


async def rerun(
    tender_id: uuid.UUID, session: AsyncSession, user: User, llm: LLMClient | None
) -> TenderEvaluation:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    if await active_checklist(session, tender.id):
        raise Conflict("Verify a single bidder from the tender")
    if tender.status is not TenderStatus.UNDER_EVALUATION:
        raise Conflict("The tender is not under evaluation")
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
    return await tender_view(session, tender)


async def tender_evaluation(
    tender_id: uuid.UUID, session: AsyncSession, user: User
) -> TenderEvaluation:
    return await tender_view(session, await get_tender_for(session, user, tender_id))


async def bid_evaluation(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    llm: LLMClient | None,
) -> BidEvaluation:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, attribute_names=["company"])
    checklist = await active_checklist(session, tender_id)
    results = await results_of(session, bid, checklist.id if checklist else None)
    view = bid_view(bid, results, checklist)
    await with_values(session, bid, view, reviewed=checklist is not None)
    view.bidder_ai = llm is not None
    view.ai_check = await ai_check_view(session, bid, checklist)
    return view


async def progress(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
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
        raise Conflict("This bid cannot be verified")
    documents = list(await session.scalars(select(Document).where(Document.bid_id == bid.id)))
    if not documents:
        raise Conflict("Upload at least one bidder document")
    if any(is_pending(document) for document in documents):
        raise Conflict("Wait for all bidder files to finish checking")
    if any(d.doc_type is None and d.status is DocumentStatus.PROCESSED for d in documents):
        raise Conflict("Choose the type of every file")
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
            return bid_view(bid, previous, checklist)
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
    return bid_view(bid, results, checklist)


async def confirm_and_verify(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ConfirmAndVerify,
    session: AsyncSession,
    user: User,
    llm: LLMClient | None,
    queue: JobQueue,
) -> BidEvaluation:
    """The officer confirms the checklist they see; this bid is then verified against it."""
    tender, _ = await _lock_bid(session, user, tender_id, bid_id)
    if tender.status not in STARTABLE:
        raise Conflict(f"The checklist can't change: {tender.status.value}")
    draft = {criterion.id: criterion for criterion in await draft_criteria(session, tender)}
    shown = {item.id: item for item in body.items}
    if shown.keys() != draft.keys():
        raise Conflict("The checklist was changed by someone else. Check it again.")
    for criterion_id, criterion in draft.items():
        values = shown[criterion_id].params
        if not values:
            continue
        params = {**criterion.params, **values}
        if problems := validate_params(criterion.check, params):
            raise Invalid(f"{criterion.title}: {'; '.join(problems)}")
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


async def run_verification(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: VerificationRun,
    session: AsyncSession,
    user: User,
    llm: LLMClient | None,
    queue: JobQueue,
) -> BidEvaluation:
    """Verify again with the confirmed checklist, e.g. after the officer answered a question."""
    if not body.documents_complete:
        raise Conflict("Confirm that you have finished uploading")
    await _lock_bid(session, user, tender_id, bid_id)  # fail early, before asking the AI
    return await _verify_bid(session, user, tender_id, bid_id, llm, queue)


async def decide(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    criterion_id: uuid.UUID,
    body: Decision,
    session: AsyncSession,
    user: User,
) -> ResultRead:
    _, bid, checklist = await _bid_under_evaluation(session, user, tender_id, bid_id)
    if checklist is None and body.status is ResultStatus.NOT_APPLICABLE:
        raise Invalid("Select an applicable status")
    results = await results_of(session, bid, checklist.id if checklist else None)
    row = next((r for r in results if r.criterion_id == criterion_id), None)
    if row is None:
        raise NotFound("No result for this criterion")
    note = (body.note or "").strip() or None
    if body.status is not row.system_status and (note is None or len(note) < 10):
        # Overriding the system must be explained: this is what a vigilance review reads.
        raise Invalid(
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
    return result_view(row)


async def accept_all(
    tender_id: uuid.UUID, bid_id: uuid.UUID, body: AcceptAll, session: AsyncSession, user: User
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
    return bid_view(bid, results, checklist)


async def finalize(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: AsyncSession, user: User
) -> BidEvaluation:
    tender, bid, checklist = await _bid_under_evaluation(session, user, tender_id, bid_id)
    results = await results_of(session, bid, checklist.id if checklist else None)
    if not results:
        raise Conflict("Run verification first")
    summary = summarise(results)
    if summary.undecided:
        raise Conflict(
            f"The officer has not decided: {', '.join(summary.undecided)}",
        )
    if bid.status is BidStatus.SHORTFALL:
        raise Conflict("Verify the remaining documents of the shortfall first")
    before = bid.status.value
    bid.status = FINAL_TO_BID[summary.overall]
    record_audit(
        session,
        action=FINALIZED,
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={"status": before},
        after={"status": bid.status.value, "failing": summary.failing, "unclear": summary.unclear},
    )
    # When every bid has a final result (and none awaits clarification), the tender is done.
    if checklist is None:
        open_bids = [b for b in await bids_of(session, tender) if b.status in OPEN_BID]
        if not open_bids:
            tender.status = TenderStatus.EVALUATED
    await session.commit()
    return bid_view(bid, results, checklist)
