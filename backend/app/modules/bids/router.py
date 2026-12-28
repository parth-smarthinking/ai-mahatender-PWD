"""Bid registration, listing, and official bid identifiers."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.db import SessionDep
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import Bid
from app.modules.bids import service
from app.modules.bids.schemas import BidCreate, BidIdentification, BidRead
from app.modules.identity.dependencies import Officer, Staff

router = APIRouter(prefix="/tenders", tags=["tenders"])


@router.post("/{tender_id}/bids", response_model=BidRead, status_code=status.HTTP_201_CREATED)
async def create_bid(
    tender_id: uuid.UUID, body: BidCreate, session: SessionDep, user: Officer
) -> Bid:
    return await service.create_bid(tender_id, body, session, user)


@router.get("/{tender_id}/bids", response_model=list[BidRead])
async def list_bids(tender_id: uuid.UUID, session: SessionDep, user: Staff) -> list[Bid]:
    return await service.list_bids(tender_id, session, user)


@router.put("/{tender_id}/bids/{bid_id}/official-id", response_model=BidRead)
async def identify_bid(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: BidIdentification,
    session: SessionDep,
    user: Officer,
) -> Bid:
    return await service.identify_bid(tender_id, bid_id, body, session, user)


@router.delete("/{tender_id}/bids/{bid_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bid(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    storage: Annotated[Storage, Depends(get_storage)],
    user: Officer,
) -> None:
    await service.delete_bid(tender_id, bid_id, session, storage, user)
