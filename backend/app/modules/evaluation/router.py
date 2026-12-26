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
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.db import SessionDep
from app.infrastructure.ai.llm import LLMClient, get_bidder_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.models import (
    User,
    UserRole,
)
from app.modules.evaluation import service
from app.modules.evaluation.progress_schemas import BidProgress
from app.modules.evaluation.schemas import (
    AcceptAll,
    BidEvaluation,
    ConfirmAndVerify,
    Decision,
    ResultRead,
    TenderEvaluation,
    VerificationRun,
)
from app.modules.identity.dependencies import require_roles
from app.modules.jobs.service import JobQueue

router = APIRouter(tags=["evaluation"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
LLMDep = Annotated[LLMClient | None, Depends(get_bidder_llm)]  # None when AI is off for bidders
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


# --- running ------------------------------------------------------------------------------


@router.post("/tenders/{tender_id}/evaluation/start", response_model=TenderEvaluation)
async def start(
    tender_id: uuid.UUID, session: SessionDep, user: Officer, llm: LLMDep
) -> TenderEvaluation:
    return await service.start(tender_id, session, user, llm)


@router.post("/tenders/{tender_id}/evaluation/rerun", response_model=TenderEvaluation)
async def rerun(
    tender_id: uuid.UUID, session: SessionDep, user: Officer, llm: LLMDep
) -> TenderEvaluation:
    return await service.rerun(tender_id, session, user, llm)


# --- reading ------------------------------------------------------------------------------


@router.get("/tenders/{tender_id}/evaluation", response_model=TenderEvaluation)
async def tender_evaluation(
    tender_id: uuid.UUID, session: SessionDep, user: Staff
) -> TenderEvaluation:
    return await service.tender_evaluation(tender_id, session, user)


@router.get("/tenders/{tender_id}/bids/{bid_id}/evaluation", response_model=BidEvaluation)
async def bid_evaluation(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff, llm: LLMDep
) -> BidEvaluation:
    return await service.bid_evaluation(tender_id, bid_id, session, user, llm)


@router.get("/tenders/{tender_id}/bids/{bid_id}/progress", response_model=BidProgress)
async def progress(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> BidProgress:
    """The live checklist while this bidder's files are read and checked."""
    return await service.progress(tender_id, bid_id, session, user)


@router.post("/tenders/{tender_id}/bids/{bid_id}/evaluation/confirm", response_model=BidEvaluation)
async def confirm_and_verify(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: ConfirmAndVerify,
    session: SessionDep,
    user: Officer,
    llm: LLMDep,
    queue: QueueDep,
) -> BidEvaluation:
    """The officer confirms the checklist they see; this bid is then verified against it."""
    return await service.confirm_and_verify(tender_id, bid_id, body, session, user, llm, queue)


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
    return await service.run_verification(tender_id, bid_id, body, session, user, llm, queue)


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
    return await service.decide(tender_id, bid_id, criterion_id, body, session, user)


@router.post(
    "/tenders/{tender_id}/bids/{bid_id}/evaluation/accept-all", response_model=BidEvaluation
)
async def accept_all(
    tender_id: uuid.UUID, bid_id: uuid.UUID, body: AcceptAll, session: SessionDep, user: Staff
) -> BidEvaluation:
    """Accept every clear system answer that is not decided yet. UNCLEAR ones are left for the
    officer: they always need a person to look at the document. With a confirmed checklist a
    fail is left too: nobody is rejected by one click for everything."""
    return await service.accept_all(tender_id, bid_id, body, session, user)


@router.post("/tenders/{tender_id}/bids/{bid_id}/evaluation/finalize", response_model=BidEvaluation)
async def finalize(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Officer
) -> BidEvaluation:
    return await service.finalize(tender_id, bid_id, session, user)
