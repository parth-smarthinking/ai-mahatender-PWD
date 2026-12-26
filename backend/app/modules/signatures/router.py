"""The signatures in a bidder's files. Code finds and compares them; an officer decides.

GET  /api/v1/tenders/{id}/bids/{bid}/signatures                  all of them, and their status
POST /api/v1/tenders/{id}/bids/{bid}/signatures/find             search the files (again)
PUT  /api/v1/tenders/{id}/bids/{bid}/signatures/{sig}            approve it, mark it wrong, ...
GET  /api/v1/tenders/{id}/bids/{bid}/signatures/{sig}/picture    its picture, cut from the page

Approving one also passes the signatures of the same bid that are almost the same picture; the
others stay in review (app/modules/signatures/review.py). Nothing here is a proof that a
signature is genuine.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.db import SessionDep
from app.infrastructure.queue.celery_queue import get_job_queue
from app.models import (
    User,
    UserRole,
)
from app.modules.identity.dependencies import require_roles
from app.modules.jobs.service import JobQueue
from app.modules.signatures import service
from app.modules.signatures.schemas import (
    SignatureDecision,
    SignatureList,
)

router = APIRouter(prefix="/tenders/{tender_id}/bids/{bid_id}/signatures", tags=["signatures"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


@router.get("", response_model=SignatureList)
async def list_signatures(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Staff
) -> SignatureList:
    return await service.list_signatures(tender_id, bid_id, session, user)


@router.post("/find", response_model=SignatureList, status_code=status.HTTP_202_ACCEPTED)
async def find(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Officer, queue: QueueDep
) -> SignatureList:
    """Search every file of the bidder. What the officer decided before is kept."""
    return await service.find(tender_id, bid_id, session, user, queue)


@router.put("/{signature_id}", response_model=SignatureList)
async def decide(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    signature_id: uuid.UUID,
    body: SignatureDecision,
    session: SessionDep,
    user: Officer,
) -> SignatureList:
    return await service.decide(tender_id, bid_id, signature_id, body, session, user)


@router.get("/{signature_id}/picture")
async def picture(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    signature_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
) -> Response:
    return Response(
        await service.picture(tender_id, bid_id, signature_id, session, user),
        media_type="image/jpeg",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )
