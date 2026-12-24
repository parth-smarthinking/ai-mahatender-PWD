"""The bidder's side: published tenders and the private pre-submission check.

GET    /api/v1/bidder/company                              my firm
POST   /api/v1/bidder/company                              register my firm (once)
GET    /api/v1/bidder/tenders                              published tenders
GET    /api/v1/bidder/tenders/{id}                         one tender with its criteria
POST   /api/v1/bidder/tenders/{id}/prechecks               start a pre-check
GET    /api/v1/bidder/prechecks                            my firm's pre-checks
GET    /api/v1/bidder/prechecks/{id}                       last checklist + files
POST   /api/v1/bidder/prechecks/{id}/documents             upload a file to check
DELETE /api/v1/bidder/prechecks/{id}/documents/{doc_id}    remove a file (e.g. a blurry scan)
POST   /api/v1/bidder/prechecks/{id}/run                   (re)build the checklist

Only users with the bidder role, and a pre-check is visible only to users of its own firm.
"""

import asyncio
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient, get_bidder_llm
from app.api.deps import require_roles
from app.core.db import SessionDep
from app.criteria.checks import CHECKS
from app.models import Company, Document, Precheck, Tender, TenderStatus, User, UserRole
from app.schemas.tender import CompanyIn, CompanyRead, DocumentUploaded
from app.services.audit import record_audit
from app.services.criteria import tender_facts
from app.services.document_upload import store_upload
from app.services.jobs import JobQueue, get_job_queue
from app.services.precheck import run_precheck, tender_criteria
from app.services.storage import Storage, get_storage

router = APIRouter(prefix="/bidder", tags=["bidder"])

Bidder = Annotated[User, Depends(require_roles(UserRole.BIDDER))]
LLMDep = Annotated[LLMClient | None, Depends(get_bidder_llm)]


class BidderTender(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reference_no: str
    title: str
    work_category: str
    estimated_cost: Decimal
    emd_amount: Decimal | None
    bid_submission_end: datetime | None
    completion_months: int | None


class BidderCriterion(BaseModel):
    code: str
    title: str
    thresholds: dict[str, Any]
    documents_needed: list[str]


class BidderTenderDetail(BidderTender):
    criteria: list[BidderCriterion]
    criteria_source: str  # "tender" (set by the officer) or "template" (standard rules)


class PrecheckRead(BaseModel):
    id: uuid.UUID
    tender_id: uuid.UUID
    tender_reference: str
    checked_at: datetime | None
    result: dict[str, Any]
    files: list[dict[str, Any]]


# --- helpers ------------------------------------------------------------------------------


def _company_id(user: User) -> uuid.UUID:
    if user.company_id is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Register your firm first: POST /api/v1/bidder/company"
        )
    return user.company_id


async def _published(session: AsyncSession, tender_id: uuid.UUID) -> Tender:
    tender = await session.get(Tender, tender_id)
    if tender is None or tender.status is not TenderStatus.PUBLISHED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tender not found")
    return tender


async def _my_precheck(session: AsyncSession, user: User, precheck_id: uuid.UUID) -> Precheck:
    precheck = await session.get(Precheck, precheck_id)
    # Another firm's pre-check "doesn't exist" for you: same 404 as a wrong id.
    if precheck is None or precheck.company_id != _company_id(user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pre-check not found")
    return precheck


async def _view(session: AsyncSession, precheck: Precheck) -> PrecheckRead:
    tender = await session.get(Tender, precheck.tender_id)
    assert tender is not None
    documents = await session.scalars(
        select(Document).where(Document.precheck_id == precheck.id).order_by(Document.created_at)
    )
    files = [
        {
            "document_id": str(d.id),
            "filename": d.original_filename,
            "doc_type": (d.extracted or {}).get("doc_type") or d.doc_type,
            "status": d.status.value,
        }
        for d in documents
    ]
    return PrecheckRead(
        id=precheck.id,
        tender_id=tender.id,
        tender_reference=tender.reference_no,
        checked_at=precheck.checked_at,
        result=precheck.result,
        files=files,
    )


# --- my firm ------------------------------------------------------------------------------


@router.get("/company", response_model=CompanyRead)
async def my_company(session: SessionDep, user: Bidder) -> Company:
    company = await session.get(Company, _company_id(user))
    assert company is not None
    return company


@router.post("/company", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
async def register_company(body: CompanyIn, session: SessionDep, user: Bidder) -> Company:
    if user.company_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Your account is already linked to a firm")
    if not body.pan:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "PAN is required")
    if await session.scalar(select(Company.id).where(Company.pan == body.pan)):
        # Never link to an existing firm on the bidder's word: anyone could type a
        # competitor's PAN. An admin checks and links the account instead.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A firm with this PAN is already registered. Ask the administrator to link "
            "your account to it.",
        )
    company = Company(**body.model_dump())
    session.add(company)
    await session.flush()
    user.company_id = company.id
    record_audit(
        session,
        action="company.registered",
        entity_type="company",
        entity_id=company.id,
        actor=user,
        after=body.model_dump(),
    )
    await session.commit()
    return company


# --- tenders ------------------------------------------------------------------------------


@router.get("/tenders", response_model=list[BidderTender])
async def published_tenders(
    session: SessionDep, _user: Bidder, work_category: str | None = None
) -> list[Tender]:
    query = select(Tender).where(Tender.status == TenderStatus.PUBLISHED)
    if work_category:
        query = query.where(Tender.work_category == work_category)
    return list(await session.scalars(query.order_by(Tender.bid_submission_end)))


@router.get("/tenders/{tender_id}", response_model=BidderTenderDetail)
async def published_tender(
    tender_id: uuid.UUID, session: SessionDep, _user: Bidder
) -> BidderTenderDetail:
    tender = await _published(session, tender_id)
    criteria = await tender_criteria(session, tender)
    values = tender_facts(tender)
    view = [
        BidderCriterion(
            code=c.code,
            title=c.title,
            documents_needed=c.evidence_doc_types,
            thresholds=CHECKS[c.check].thresholds(c.params, values).values
            if c.check in CHECKS
            else {},
        )
        for c in criteria
    ]
    return BidderTenderDetail(
        **BidderTender.model_validate(tender).model_dump(),
        criteria=view,
        criteria_source="tender" if criteria and criteria[0].id else "template",
    )


# --- pre-checks ---------------------------------------------------------------------------


@router.post(
    "/tenders/{tender_id}/prechecks",
    response_model=PrecheckRead,
    status_code=status.HTTP_201_CREATED,
)
async def start_precheck(tender_id: uuid.UUID, session: SessionDep, user: Bidder) -> PrecheckRead:
    tender = await _published(session, tender_id)
    precheck = Precheck(tender_id=tender.id, company_id=_company_id(user), created_by_id=user.id)
    session.add(precheck)
    await session.commit()
    return await _view(session, precheck)


@router.get("/prechecks", response_model=list[PrecheckRead])
async def my_prechecks(session: SessionDep, user: Bidder) -> list[PrecheckRead]:
    rows = await session.scalars(
        select(Precheck)
        .where(Precheck.company_id == _company_id(user))
        .order_by(Precheck.created_at.desc())
    )
    return [await _view(session, p) for p in rows]


@router.get("/prechecks/{precheck_id}", response_model=PrecheckRead)
async def get_precheck(precheck_id: uuid.UUID, session: SessionDep, user: Bidder) -> PrecheckRead:
    return await _view(session, await _my_precheck(session, user, precheck_id))


@router.post(
    "/prechecks/{precheck_id}/documents",
    response_model=DocumentUploaded,
    status_code=status.HTTP_201_CREATED,
)
async def upload_precheck_document(
    precheck_id: uuid.UUID,
    session: SessionDep,
    user: Bidder,
    storage: Annotated[Storage, Depends(get_storage)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[str | None, Form(pattern=r"^[a-z][a-z0-9_]{2,79}$")] = None,
) -> DocumentUploaded:
    precheck = await _my_precheck(session, user, precheck_id)
    tender = await _published(session, precheck.tender_id)
    return await store_upload(
        session=session,
        storage=storage,
        queue=queue,
        user=user,
        tender=tender,
        bid=None,
        precheck=precheck,
        file=file,
        doc_type=doc_type,
    )


@router.delete(
    "/prechecks/{precheck_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_precheck_document(
    precheck_id: uuid.UUID,
    document_id: uuid.UUID,
    session: SessionDep,
    user: Bidder,
    storage: Annotated[Storage, Depends(get_storage)],
) -> None:
    precheck = await _my_precheck(session, user, precheck_id)
    document = await session.get(Document, document_id)
    if document is None or document.precheck_id != precheck.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    key = document.storage_key
    await session.delete(document)
    await session.commit()
    await asyncio.to_thread(storage.delete, key)  # a private trial file: no need to keep it


@router.post("/prechecks/{precheck_id}/run", response_model=PrecheckRead)
async def run(
    precheck_id: uuid.UUID, session: SessionDep, user: Bidder, llm: LLMDep
) -> PrecheckRead:
    precheck = await _my_precheck(session, user, precheck_id)
    await _published(session, precheck.tender_id)
    await run_precheck(session, llm, precheck)
    await session.commit()
    return await _view(session, precheck)
