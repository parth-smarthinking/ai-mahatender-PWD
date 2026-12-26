"""A bidder's firm, the published tenders, and private checks of the firm's own files."""

import asyncio
import uuid

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Invalid, NotFound
from app.criteria.checks import CHECKS
from app.infrastructure.ai.llm import LLMClient
from app.infrastructure.storage.s3 import Storage
from app.models import Company, Document, Precheck, Tender, TenderStatus, User
from app.modules.bids.schemas import CompanyIn
from app.modules.documents.schemas import DocumentUploaded
from app.modules.documents.upload import store_upload
from app.modules.jobs.service import JobQueue
from app.modules.prechecks.check import run_precheck, tender_criteria
from app.modules.prechecks.schemas import (
    BidderCriterion,
    BidderTender,
    BidderTenderDetail,
    PrecheckRead,
)
from app.modules.tenders.facts import tender_facts
from app.services.audit import record_audit


def _company_id(user: User) -> uuid.UUID:
    if user.company_id is None:
        raise Conflict("Register your firm first: POST /api/v1/bidder/company")
    return user.company_id


async def _published(session: AsyncSession, tender_id: uuid.UUID) -> Tender:
    tender = await session.get(Tender, tender_id)
    if tender is None or tender.status is not TenderStatus.PUBLISHED:
        raise NotFound("Tender not found")
    return tender


async def _my_precheck(session: AsyncSession, user: User, precheck_id: uuid.UUID) -> Precheck:
    precheck = await session.get(Precheck, precheck_id)
    # Another firm's pre-check "doesn't exist" for you: same 404 as a wrong id.
    if precheck is None or precheck.company_id != _company_id(user):
        raise NotFound("Pre-check not found")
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


async def my_company(session: AsyncSession, user: User) -> Company:
    company = await session.get(Company, _company_id(user))
    assert company is not None
    return company


async def register_company(body: CompanyIn, session: AsyncSession, user: User) -> Company:
    if user.company_id is not None:
        raise Conflict("Your account is already linked to a firm")
    if not body.pan:
        raise Invalid("PAN is required")
    if await session.scalar(select(Company.id).where(Company.pan == body.pan)):
        # Never link to an existing firm on the bidder's word: anyone could type a
        # competitor's PAN. An admin checks and links the account instead.
        raise Conflict(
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


async def published_tenders(
    session: AsyncSession, _user: User, work_category: str | None = None
) -> list[Tender]:
    query = select(Tender).where(Tender.status == TenderStatus.PUBLISHED)
    if work_category:
        query = query.where(Tender.work_category == work_category)
    return list(await session.scalars(query.order_by(Tender.bid_submission_end)))


async def published_tender(
    tender_id: uuid.UUID, session: AsyncSession, _user: User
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


async def start_precheck(tender_id: uuid.UUID, session: AsyncSession, user: User) -> PrecheckRead:
    tender = await _published(session, tender_id)
    precheck = Precheck(tender_id=tender.id, company_id=_company_id(user), created_by_id=user.id)
    session.add(precheck)
    await session.commit()
    return await _view(session, precheck)


async def my_prechecks(session: AsyncSession, user: User) -> list[PrecheckRead]:
    rows = await session.scalars(
        select(Precheck)
        .where(Precheck.company_id == _company_id(user))
        .order_by(Precheck.created_at.desc())
    )
    return [await _view(session, p) for p in rows]


async def get_precheck(precheck_id: uuid.UUID, session: AsyncSession, user: User) -> PrecheckRead:
    return await _view(session, await _my_precheck(session, user, precheck_id))


async def upload_precheck_document(
    precheck_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    storage: Storage,
    queue: JobQueue,
    file: UploadFile,
    doc_type: str | None = None,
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


async def delete_precheck_document(
    precheck_id: uuid.UUID,
    document_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    storage: Storage,
) -> None:
    precheck = await _my_precheck(session, user, precheck_id)
    document = await session.get(Document, document_id)
    if document is None or document.precheck_id != precheck.id:
        raise NotFound("Document not found")
    key = document.storage_key
    await session.delete(document)
    await session.commit()
    await asyncio.to_thread(storage.delete, key)  # a private trial file: no need to keep it


async def run(
    precheck_id: uuid.UUID, session: AsyncSession, user: User, llm: LLMClient | None
) -> PrecheckRead:
    precheck = await _my_precheck(session, user, precheck_id)
    await _published(session, precheck.tender_id)
    await run_precheck(session, llm, precheck)
    await session.commit()
    return await _view(session, precheck)
