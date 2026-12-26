"""HTTP endpoints for tender pricing and comparative statements."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status

from app.core.db import SessionDep
from app.models import User, UserRole
from app.modules.documents.validation import XLSX, UploadRejected
from app.modules.identity.dependencies import require_roles
from app.modules.pricing import service
from app.modules.pricing.boq_sheet import BoqError
from app.modules.pricing.schemas import ComparativeCreate, PriceReopen, PriceState

router = APIRouter(prefix="/tenders", tags=["price evaluation"])

Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]

XLSX_TYPE = XLSX.content_type


@contextmanager
def _pricing_errors() -> Iterator[None]:
    try:
        yield
    except service.PricedBidNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except service.PricingConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except (BoqError, UploadRejected) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/{tender_id}/price", response_model=PriceState)
async def get_price(tender_id: uuid.UUID, session: SessionDep, user: Staff) -> PriceState:
    return await service.get_price(tender_id, session, user)


@router.post("/{tender_id}/price/bids/{bid_id}/boq", response_model=PriceState)
async def upload_boq(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
    session: SessionDep,
    user: Officer,
) -> PriceState:
    with _pricing_errors():
        return await service.upload_boq(
            tender_id, bid_id, session, user, file=file.file, filename=file.filename
        )


@router.delete("/{tender_id}/price/bids/{bid_id}/boq", response_model=PriceState)
async def remove_boq(
    tender_id: uuid.UUID, bid_id: uuid.UUID, session: SessionDep, user: Officer
) -> PriceState:
    with _pricing_errors():
        return await service.remove_boq(tender_id, bid_id, session, user)


@router.post("/{tender_id}/price/rank", response_model=PriceState)
async def rank_bids(tender_id: uuid.UUID, session: SessionDep, user: Officer) -> PriceState:
    with _pricing_errors():
        return await service.rank_bids(tender_id, session, user)


@router.post("/{tender_id}/price/reopen", response_model=PriceState)
async def reopen_prices(
    tender_id: uuid.UUID, body: PriceReopen, session: SessionDep, user: Officer
) -> PriceState:
    with _pricing_errors():
        return await service.reopen_prices(tender_id, session, user, reason=body.reason)


@router.post(
    "/{tender_id}/price/comparative",
    response_class=Response,
    responses={200: {"content": {XLSX_TYPE: {}}}},
)
async def comparative_statement(
    tender_id: uuid.UUID, body: ComparativeCreate, session: SessionDep, user: Officer
) -> Response:
    with _pricing_errors():
        content, filename = await service.comparative_statement(
            tender_id, session, user, office=body.office, authority=body.authority
        )
    return Response(
        content=content,
        media_type=XLSX_TYPE,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
