"""Tenders, the bids on them, and their uploaded documents.

POST /api/v1/tenders                                    create (officer, admin)
POST /api/v1/tenders/upload                             a tender from its papers alone (DTP,
                                                        notice, BOQ): details read from them
GET  /api/v1/tenders                                    list, filter by work_category/status
GET  /api/v1/tenders/{id}                               one tender
PUT  /api/v1/tenders/{id}/region                        set or change its PWD region
POST /api/v1/tenders/{id}/bids                          record a bidder (officer, admin)
GET  /api/v1/tenders/{id}/bids                          bids on the tender
POST /api/v1/tenders/{id}/documents                     upload a tender file (NIT, BOQ)
POST /api/v1/tenders/{id}/bids/{bid_id}/documents       upload a bidder's file
DELETE /api/v1/tenders/{id}/bids/{bid_id}/documents/{doc_id}          uploaded by mistake
PUT  /api/v1/tenders/{id}/bids/{bid_id}/documents/{doc_id}/parts       documents in one PDF
POST /api/v1/tenders/{id}/bids/{bid_id}/documents/{doc_id}/parts/find  AI suggests them
GET  /api/v1/tenders/{id}/documents                     every file of the tender

Reading needs any staff role; changing needs tender_officer or admin. Bidders have no access
here: their own tools (pre-submission check) come in a later step.
"""

import asyncio
import logging
import re
import secrets
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import ValidationError
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.boq import excel_text
from app.ai.doc_types import load_document_types
from app.ai.llm import LLMClient, get_bidder_llm, get_llm
from app.ai.pages import read_pages
from app.ai.tender_details import fill_missing
from app.ai.tender_facts import DTP_PAGES, NOTICE_PAGES, TenderFacts, read_tender_facts
from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.db import SessionDep
from app.models import (
    Bid,
    BidStatus,
    Company,
    Document,
    DocumentStatus,
    Job,
    Tender,
    TenderStatus,
    User,
    UserRole,
)
from app.schemas.tender import (
    BidCreate,
    BidIdentification,
    BidRead,
    DocumentParts,
    DocumentRead,
    DocumentUploaded,
    TenderCreate,
    TenderRead,
    TenderRegion,
)
from app.schemas.verification import TECHNICAL_TYPES, DocumentType, ReviewedFacts
from app.services import checklist_ahead
from app.services.access import can_access_department, get_bid_for, get_tender_for
from app.services.audit import record_audit
from app.services.checklists import SOURCE_TYPES, lock_tender
from app.services.document_parts import (
    FIND_KIND,
    MERGED,
    new_part,
    part_key,
    parts_of,
    read_with_ai,
    seen_by_officer,
)
from app.services.document_upload import is_pending, store_upload
from app.services.jobs import JobQueue, get_job_queue, new_job
from app.services.regions import guess_region, region_codes
from app.services.requirements import is_running
from app.services.storage import Storage, get_storage, is_draft_file
from app.services.uploads import PDF, XLS, XLSX, CheckedUpload, UploadRejected, check_upload
from app.tender_docs.values import IST

log = logging.getLogger(__name__)
router = APIRouter(prefix="/tenders", tags=["tenders"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]
TenderFile = Annotated[UploadFile | None, File()]
# Upload tender: form field -> document type in the Tenders section
PAPERS = {"dtp": "dtp", "notice": "nit", "boq": "boq"}


# --- tenders -----------------------------------------------------------------------------


@router.post("", response_model=TenderRead, status_code=status.HTTP_201_CREATED)
async def create_tender(body: TenderCreate, session: SessionDep, user: Officer) -> Tender:
    tender = await _new_tender(session, body, user)
    await session.commit()
    await session.refresh(tender)
    return tender


async def _new_tender(session: AsyncSession, body: TenderCreate, user: User) -> Tender:
    """Add a tender (not committed): the officer's own department; a new reference only."""
    if user.role is UserRole.ADMIN:
        department_id = body.department_id
        if department_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "department_id is required")
    else:
        if user.department_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your account has no department")
        department_id = user.department_id  # officers can't create for another department

    _check_region(body.region)
    if await session.scalar(select(Tender.id).where(same_reference(body.reference_no))):
        raise HTTPException(status.HTTP_409_CONFLICT, "A tender with this reference exists")

    tender = Tender(**body.model_dump(exclude={"department_id"}), department_id=department_id)
    session.add(tender)
    try:
        await session.flush()
    except IntegrityError:  # saved by someone else since the check above
        await session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A tender with this reference exists"
        ) from None
    record_audit(
        session,
        action="tender.created",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={"reference_no": tender.reference_no, "estimated_cost": str(tender.estimated_cost)},
    )
    return tender


def same_reference(reference: str) -> ColumnElement[bool]:
    """ "abc/12" and "ABC/12" are the same tender."""
    return func.lower(Tender.reference_no) == " ".join(reference.split())[:100].lower()


def _check_region(region: str | None) -> None:
    if region is not None and region not in region_codes():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown region '{region}'")


def _papers(files: dict[str, UploadFile | None]) -> dict[str, tuple[UploadFile, CheckedUpload]]:
    """Upload tender's files, checked: the DTP and notice are PDFs, the BOQ a PDF or Excel."""
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    checked: dict[str, tuple[UploadFile, CheckedUpload]] = {}
    for name, file in files.items():
        if file is None or not file.filename:
            continue
        try:
            result = check_upload(
                file.file, file.filename, max_bytes, allow_legacy_boq=name == "boq"
            )
        except UploadRejected as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{name.upper()}: {exc}"
            ) from None
        allowed = (PDF, XLS, XLSX) if name == "boq" else (PDF,)
        if result.kind not in allowed:
            kinds = "a PDF or Excel file" if name == "boq" else "a PDF"
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{name.upper()}: send {kinds}"
            )
        checked[name] = (file, result)
    if not checked:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Add at least one file: DTP, notice or BOQ"
        )
    return checked


def _check_typed(officer: dict[str, Any]) -> None:
    """What the officer typed, checked with a plain message for each kind of mistake."""
    names = {"estimated_cost": "Estimated cost", "emd": "Earnest money"}
    for key, name in names.items():
        if key in officer and not re.fullmatch(r"[0-9]{1,14}(\.[0-9]{1,2})?", officer[key]):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"{name}: give the amount in rupees, for example 7,82,88,775",
            )
    if "bid_end" in officer:
        try:
            datetime.fromisoformat(officer["bid_end"])
        except ValueError:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Bid closing: give a date and time"
            ) from None


def _read_papers(
    papers: dict[str, tuple[UploadFile, CheckedUpload]],
) -> tuple[TenderFacts, list[str]]:
    """The tender's details from the text of its papers (notice, DTP, BOQ), found by their
    printed labels, and the text itself (for the region). No AI: a scanned page gives nothing.
    Empty if nothing can be read."""
    texts: list[str] = []
    boq_text = None
    try:
        for name, limit in (("notice", NOTICE_PAGES), ("dtp", DTP_PAGES)):
            if name in papers:
                stream = papers[name][0].file
                stream.seek(0)
                pages = read_pages(stream.read(), PDF.content_type, limit)
                texts += [p.text for p in pages if p.text]
        if "boq" in papers:
            boq, result = papers["boq"]
            boq.file.seek(0)
            data = boq.file.read()
            if result.kind == PDF:
                boq_text = " ".join(p.text or "" for p in read_pages(data, PDF.content_type, 3))
            else:
                boq_text = excel_text(data)
    except Exception:  # a locked or broken file: the tender is made with stand-ins
        log.exception("could not read the tender papers")
    finally:
        for upload, _ in papers.values():
            upload.file.seek(0)  # stored next, from the start
    return read_tender_facts(texts, boq_text), texts


@router.post("/upload", response_model=TenderRead, status_code=status.HTTP_201_CREATED)
async def upload_tender(
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    llm: Annotated[LLMClient | None, Depends(get_llm)],
    dtp: TenderFile = None,
    notice: TenderFile = None,
    boq: TenderFile = None,
    # The officer's own details (all optional): what they type wins over what the files say
    reference_no: Annotated[str | None, Form()] = None,
    title: Annotated[str | None, Form()] = None,
    estimated_cost: Annotated[str | None, Form()] = None,
    emd_amount: Annotated[str | None, Form()] = None,
    bid_submission_end: Annotated[str | None, Form()] = None,  # ISO date-time, India time
    completion_months: Annotated[str | None, Form()] = None,
    department_id: Annotated[uuid.UUID | None, Form()] = None,
    region: Annotated[str | None, Form()] = None,  # empty: guessed from the papers
) -> Tender:
    """Upload tender: the officer gives only the papers (any of DTP, notice, BOQ). The details
    (reference, name of work, estimated cost, EMD, bid closing, completion) are read from their
    text by code (app/ai/tender_facts.py); if some are not found, the AI is asked and its answer
    checked against the text (app/ai/tender_details.py),
    the tender is created, and the papers become its documents (read like any tender file).

    Without a printed reference the tender gets UPLOAD-<date-time>-<4 letters>; without a name
    of work, the file's name. Only the estimated cost has no stand-in: 422 {code: "no_cost"}
    asks for it.
    Any detail the officer typed is used instead of what the files say."""
    # Every file is checked before anything is saved: a bad file leaves no half-made tender.
    papers = await asyncio.to_thread(_papers, {"dtp": dtp, "notice": notice, "boq": boq})
    facts, texts = await asyncio.to_thread(_read_papers, papers)
    paper_text = "\n".join(texts)
    typed = {
        "reference_no": reference_no,
        "title": title,
        "estimated_cost": (estimated_cost or "").replace(",", ""),
        "emd": (emd_amount or "").replace(",", ""),
        "bid_end": bid_submission_end,
        "completion_months": completion_months,
    }
    officer = {k: " ".join(v.split()) for k, v in typed.items() if v and v.strip()}
    if "completion_months" in officer:
        if not re.fullmatch(r"[0-9]{1,3}", officer["completion_months"]):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Completion period: give whole months"
            )
        officer["completion_months"] = int(officer["completion_months"])  # type: ignore[assignment]
    # What the officer typed need not be asked of the AI
    known = TenderFacts(values={**facts.values, **officer})
    by_ai = await fill_missing(llm, known, texts)
    facts.values |= {k: known.values[k] for k in by_ai}
    facts.quotes |= known.quotes
    read = {**facts.values, **officer}  # the officer's own values win

    cost = read.get("estimated_cost")
    if cost in (None, ""):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"code": "no_cost",
             "message": "The estimated cost is not printed in these files. Add the notice or "
                        "DTP that gives it, or type it."},
        )  # fmt: skip
    reference = read.get("reference_no") or (
        # The last part keeps two uploads of the same second apart
        f"UPLOAD-{datetime.now(IST):%Y%m%d-%H%M%S}-{secrets.token_hex(2).upper()}"
    )
    existing = await session.scalar(select(Tender).where(same_reference(reference)))
    if existing is not None:
        mine = can_access_department(user, existing.department_id)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "duplicate", "reference_no": existing.reference_no,
             "tender_id": str(existing.id) if mine else None,
             "message": f"A tender with the reference {existing.reference_no} is already in "
                        "Tenders."},
        )  # fmt: skip
    _check_typed(officer)
    # A misread EMD must not stop the upload: the officer sees it empty and fills it in.
    if "emd" not in officer and read.get("emd") and Decimal(str(read["emd"])) > Decimal(str(cost)):
        for found in (read, facts.values, facts.quotes):
            found.pop("emd", None)
    first = next(iter(papers.values()))[0]
    title = read.get("title") or Path(first.filename or "Tender").stem
    closing = None
    try:
        if read.get("bid_end"):
            # A date alone closes at 5 pm, the usual Mahatenders practice
            end = str(read["bid_end"])
            closing = datetime.fromisoformat(end + ("T17:00" if len(end) == 10 else ""))
            closing = closing if closing.tzinfo else closing.replace(tzinfo=IST)
            if "bid_end" not in officer and not 1990 <= closing.year <= datetime.now(IST).year + 20:
                closing = None  # misread
        body = TenderCreate(
            reference_no=reference[:100],
            title=title[:500] if len(title) >= 3 else f"Tender {title}",
            estimated_cost=Decimal(str(cost)),
            emd_amount=Decimal(str(read["emd"])) if read.get("emd") is not None else None,
            bid_submission_end=closing,
            completion_months=read.get("completion_months"),
            # The officer's choice, else the region whose districts the papers name
            region=(region or "").strip() or guess_region(title, paper_text),
            department_id=department_id,
        )
    except ValidationError as exc:
        # In words for the officer, not pydantic's own text
        said = "; ".join(str(e["msg"]).removeprefix("Value error, ") for e in exc.errors())
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, said) from None

    tender = await _new_tender(session, body, user)
    # Where each value came from, for anyone who wants to check it later.
    tender.details = {
        **(tender.details or {}),
        "read_from_files": {
            "values": facts.values,
            "quotes": facts.quotes,
            "by": "text patterns",
            "by_ai": by_ai,
            "model": known.model,
        },
        "typed_by_officer": officer,
    }
    record_audit(
        session, action="tender.files_read", entity_type="tender", entity_id=tender.id,
        actor=user,
        after={"files": {k: f.filename for k, (f, _) in papers.items()},
               "read": facts.values, "quotes": facts.quotes, "typed": officer},
    )  # fmt: skip
    await session.commit()
    await session.refresh(tender)
    for name, (file, _) in papers.items():
        await lock_tender(session, tender)
        await store_upload(
            session=session, storage=storage, queue=queue, user=user, tender=tender, bid=None,
            file=file, doc_type=PAPERS[name],
        )  # fmt: skip
    await session.refresh(tender)
    return tender


@router.get("", response_model=list[TenderRead])
async def list_tenders(
    session: SessionDep,
    user: Staff,
    work_category: str | None = None,
    # ?status=published in the URL ("status" is taken by the fastapi import, hence the alias)
    tender_status: Annotated[TenderStatus | None, Query(alias="status")] = None,
) -> list[Tender]:
    query = select(Tender).order_by(Tender.created_at.desc())
    if user.role is not UserRole.ADMIN:
        query = query.where(Tender.department_id == user.department_id)
    if work_category:
        query = query.where(Tender.work_category == work_category)
    if tender_status:
        query = query.where(Tender.status == tender_status)
    return list(await session.scalars(query))


@router.get("/{tender_id}", response_model=TenderRead)
async def get_tender(tender_id: uuid.UUID, session: SessionDep, user: Staff) -> Tender:
    return await get_tender_for(session, user, tender_id)


@router.put("/{tender_id}/region", response_model=TenderRead)
async def set_tender_region(
    tender_id: uuid.UUID, body: TenderRegion, session: SessionDep, user: Officer
) -> Tender:
    """Set or change the tender's PWD region (None clears it). Recorded in the audit log."""
    tender = await get_tender_for(session, user, tender_id)
    _check_region(body.region)
    before = tender.region
    tender.region = body.region
    record_audit(
        session, action="tender.region_changed", entity_type="tender", entity_id=tender.id,
        actor=user, before={"region": before}, after={"region": body.region},
    )  # fmt: skip
    await session.commit()
    await session.refresh(tender)
    return tender


@router.post("/{tender_id}/publish", response_model=TenderRead)
async def publish_tender(tender_id: uuid.UUID, session: SessionDep, user: Officer) -> Tender:
    """Draft -> published: from now on bidders can see it and run pre-checks against it."""
    tender = await get_tender_for(session, user, tender_id)
    if tender.status is not TenderStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Tender is already {tender.status.value}")
    tender.status = TenderStatus.PUBLISHED
    record_audit(
        session,
        action="tender.published",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        before={"status": "draft"},
        after={"status": "published"},
    )
    await session.commit()
    await session.refresh(tender)
    return tender


# --- bids --------------------------------------------------------------------------------


@router.post("/{tender_id}/bids", response_model=BidRead, status_code=status.HTTP_201_CREATED)
async def create_bid(
    tender_id: uuid.UUID, body: BidCreate, session: SessionDep, user: Officer
) -> Bid:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    if body.official_bid_id and await session.scalar(
        select(Bid.id).where(
            Bid.tender_id == tender.id,
            Bid.official_bid_id == body.official_bid_id,
        )
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "This official Bid ID already exists")
    if not body.official_bid_id and not body.company.pan:
        # Nothing but the name tells this bidder apart: the same name twice is a slip.
        same_name = select(Bid.id).join(Company, Bid.company_id == Company.id)
        if await session.scalar(
            same_name.where(
                Bid.tender_id == tender.id,
                func.lower(Company.name) == body.company.name.strip().lower(),
            ).limit(1)
        ):
            raise HTTPException(status.HTTP_409_CONFLICT, "This company already has a bid here")

    # The same firm bids on many tenders: reuse it when we know its PAN.
    company = None
    if body.company.pan:
        company = await session.scalar(select(Company).where(Company.pan == body.company.pan))
    if company is None:
        company = Company(**body.company.model_dump())
        try:
            async with session.begin_nested():
                session.add(company)
        except IntegrityError:  # the same firm was just added with a bid on another tender
            company = await session.scalar(select(Company).where(Company.pan == body.company.pan))
            if company is None:
                raise

    duplicate = await session.scalar(
        select(Bid.id).where(Bid.tender_id == tender.id, Bid.company_id == company.id)
    )
    if duplicate:
        raise HTTPException(status.HTTP_409_CONFLICT, "This company already has a bid here")

    bid = Bid(
        tender_id=tender.id,
        company=company,
        submitted_at=body.submitted_at,
        official_bid_id=body.official_bid_id,
    )
    session.add(bid)
    await session.flush()
    record_audit(
        session,
        action="bid.created",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        after={
            "tender_id": str(tender.id),
            "company": company.name,
            "official_bid_id": bid.official_bid_id,
        },
    )
    await session.commit()
    await session.refresh(bid, attribute_names=["status", "created_at"])
    return bid


@router.get("/{tender_id}/bids", response_model=list[BidRead])
async def list_bids(tender_id: uuid.UUID, session: SessionDep, user: Staff) -> list[Bid]:
    tender = await get_tender_for(session, user, tender_id)
    query = (
        select(Bid)
        .where(Bid.tender_id == tender.id)
        .options(selectinload(Bid.company))  # lazy="raise": we load companies explicitly
        .order_by(Bid.created_at)
    )
    return list(await session.scalars(query))


@router.put("/{tender_id}/bids/{bid_id}/official-id", response_model=BidRead)
async def identify_bid(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    body: BidIdentification,
    session: SessionDep,
    user: Officer,
) -> Bid:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.official_bid_id not in (None, body.official_bid_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid already has an official ID")
    existing = await session.scalar(
        select(Bid.id).where(
            Bid.tender_id == tender.id,
            Bid.official_bid_id == body.official_bid_id,
            Bid.id != bid.id,
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "This official Bid ID already exists")
    if bid.official_bid_id is None:
        bid.official_bid_id = body.official_bid_id
        record_audit(
            session,
            action="bid.identified",
            entity_type="bid",
            entity_id=bid.id,
            actor=user,
            after={"official_bid_id": body.official_bid_id},
        )
        await session.commit()
    await session.refresh(bid, attribute_names=["company"])
    return bid


LLMDep = Annotated[LLMClient | None, Depends(get_bidder_llm)]  # None: AI off for bidder files

DELETABLE = {
    BidStatus.SUBMITTED,
    BidStatus.UNDER_EVALUATION,
    BidStatus.CLARIFICATION_REQUESTED,
    BidStatus.SHORTFALL,
}

# --- documents ---------------------------------------------------------------------------

# A bidder's file may also be one of these: the priced BOQ, or a file nobody could name
OTHERS = ("boq_quoted", "boq", "other", MERGED)
DocType = Annotated[str | None, Form(pattern=r"^[a-z][a-z0-9_]{2,79}$")]


@router.post(
    "/{tender_id}/documents",
    response_model=DocumentUploaded,
    status_code=status.HTTP_201_CREATED,
)
async def upload_tender_document(
    tender_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    file: Annotated[UploadFile, File()],
    doc_type: DocType = None,
) -> DocumentUploaded:
    tender = await get_tender_for(session, user, tender_id)
    if doc_type in SOURCE_TYPES:
        await lock_tender(session, tender)
    return await store_upload(
        session=session,
        storage=storage,
        queue=queue,
        user=user,
        tender=tender,
        bid=None,
        file=file,
        doc_type=doc_type,
    )


@router.post(
    "/{tender_id}/bids/{bid_id}/documents",
    response_model=DocumentUploaded,
    status_code=status.HTTP_201_CREATED,
)
async def upload_bid_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    tender_llm: Annotated[LLMClient | None, Depends(get_llm)],
    file: Annotated[UploadFile, File()],
    doc_type: DocType = None,
) -> DocumentUploaded:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    if doc_type is not None and doc_type not in {*load_document_types(), *TECHNICAL_TYPES, *OTHERS}:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown document type '{doc_type}'"
        )
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid was withdrawn")
    stored = await store_upload(
        session=session,
        storage=storage,
        queue=queue,
        user=user,
        tender=tender,
        bid=bid,
        file=file,
        doc_type=doc_type,
    )
    # The checklist comes next: read the tender notice for it while the files are processed.
    if tender_llm is not None and (job := await checklist_ahead.start(session, tender)):
        await session.commit()
        queue.enqueue(job.id)
    return stored


@router.put("/{tender_id}/bids/{bid_id}/documents/{document_id}/facts", response_model=DocumentRead)
async def review_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: ReviewedFacts,
    session: SessionDep,
    user: Officer,
) -> Document:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid was withdrawn")
    document = await session.get(Document, document_id)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bid document not found")
    if document.status is not DocumentStatus.PROCESSED:
        raise HTTPException(status.HTTP_409_CONFLICT, "The file must pass inspection first")
    if body.page and body.page > (document.quality.get("pages") or 1):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Page is outside the file")
    try:
        fields = body.fields_for(document.doc_type)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    old = document.reviewed_facts
    # Answers add up: answering one more question keeps the earlier answers.
    reviewed = {
        "page": body.page or old.get("page"),
        "fields": {**(old.get("fields") or {}), **fields},
    }
    if reviewed != old:
        document.reviewed_facts = reviewed
        bid.verification_dirty = True
        record_audit(
            session,
            action="document.facts_reviewed",
            entity_type="document",
            entity_id=document.id,
            actor=user,
            before=old,
            after=reviewed,
        )
        await session.commit()
    return document


@router.put("/{tender_id}/bids/{bid_id}/documents/{document_id}/type", response_model=DocumentRead)
async def set_document_type(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentType,
    session: SessionDep,
    user: Officer,
    queue: QueueDep,
    llm: LLMDep,
) -> Document:
    """The officer says what kind of document a file is. If the AI read it as something else,
    it reads the file again as this type."""
    if body.doc_type not in set(load_document_types()) | TECHNICAL_TYPES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown document type")
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid was withdrawn")
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bid document not found")
    if is_pending(document):
        raise HTTPException(status.HTTP_409_CONFLICT, "Wait until the file has been checked")
    if document.doc_type == MERGED:
        raise HTTPException(status.HTTP_409_CONFLICT, "This file is split into documents")
    if document.doc_type == body.doc_type:
        return document
    before = document.doc_type
    document.doc_type = body.doc_type
    seen_by_officer(document)
    document.reviewed_facts = {}  # the answers were about another kind of document
    bid.verification_dirty = True
    job = None
    if (
        llm is not None
        and document.quality.get("readable")
        and body.doc_type in load_document_types()
        and (document.extracted or {}).get("doc_type") != body.doc_type
        and document.content_type not in (XLS.content_type, XLSX.content_type)
    ):
        job = read_with_ai(session, document)
    record_audit(
        session,
        action="document.type_set",
        entity_type="document",
        entity_id=document.id,
        actor=user,
        before={"doc_type": before},
        after={"doc_type": body.doc_type},
    )
    await session.commit()
    await session.refresh(document)
    if job is not None:
        queue.enqueue(job.id)
    return document


@router.put(
    "/{tender_id}/bids/{bid_id}/documents/{document_id}/parts", response_model=list[DocumentRead]
)
async def set_document_parts(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentParts,
    session: SessionDep,
    user: Officer,
    queue: QueueDep,
    llm: LLMDep,
) -> list[Document]:
    """The officer says which pages of an uploaded PDF are which document. A document whose
    type and pages stay the same keeps what was read and answered about it."""
    bid, document = await _merged_candidate(session, user, tender_id, bid_id, document_id)
    total = document.quality["pages"]
    known = set(load_document_types()) | TECHNICAL_TYPES
    for part in body.parts:
        if part.doc_type not in known:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown document type")
        if not part.page_from <= part.page_to <= total:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Pages {part.page_from}-{part.page_to} are not in the file (1-{total})",
            )
    wanted = [part_key(p.doc_type, p.page_from, p.page_to) for p in body.parts]
    if len(set(wanted)) != len(wanted):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The same document twice")

    old = await parts_of(session, document)
    before = [part_key(p.doc_type, p.page_from, p.page_to) for p in old]
    kept = [p for p, key in zip(old, before, strict=True) if key in wanted]
    kept_keys = {part_key(p.doc_type, p.page_from, p.page_to) for p in kept}
    jobs = []
    for row in old:
        if row not in kept:
            await session.delete(row)
    for doc_type, page_from, page_to in wanted:
        if (doc_type, page_from, page_to) in kept_keys:
            continue
        row = new_part(document, doc_type, page_from, page_to)
        session.add(row)
        if llm is not None and doc_type in load_document_types():
            jobs.append(read_with_ai(session, row))
    seen_by_officer(document)
    if body.parts:
        document.doc_type = MERGED
        document.reviewed_facts = {}
    elif document.doc_type == MERGED:
        document.doc_type = None
    if set(before) != set(wanted):
        bid.verification_dirty = True
        record_audit(
            session,
            action="document.parts_set",
            entity_type="document",
            entity_id=document.id,
            actor=user,
            before={"parts": before},
            after={"parts": wanted},
        )
    await session.commit()
    for job in jobs:
        queue.enqueue(job.id)
    return await parts_of(session, document)


@router.post(
    "/{tender_id}/bids/{bid_id}/documents/{document_id}/parts/find",
    response_model=DocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def find_document_parts(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    queue: QueueDep,
    llm: LLMDep,
) -> Document:
    """The AI looks for the documents in this file again, in the background."""
    _, document = await _merged_candidate(session, user, tender_id, bid_id, document_id)
    if llm is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "AI is off for bidder files")
    if document.quality.get("parts_status") in ("queued", "reading"):
        job = await session.get(Job, uuid.UUID(document.quality["parts_job"]))
        if is_running(job):
            return document
    job = new_job(session, FIND_KIND, {"document_id": str(document.id)})
    document.quality = {
        **document.quality,
        "parts_status": "queued",
        "parts_job": str(job.id),
    }
    record_audit(
        session,
        action="document.parts_requested",
        entity_type="document",
        entity_id=document.id,
        actor=user,
    )
    await session.commit()
    await session.refresh(document)
    queue.enqueue(job.id)
    return document


async def _merged_candidate(
    session: AsyncSession,
    user: User,
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
) -> tuple[Bid, Document]:
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status is BidStatus.WITHDRAWN:
        raise HTTPException(status.HTTP_409_CONFLICT, "This bid was withdrawn")
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bid document not found")
    if document.part_of is not None or document.content_type != PDF.content_type:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose an uploaded PDF")
    if is_pending(document):
        raise HTTPException(status.HTTP_409_CONFLICT, "Wait until the file has been checked")
    if not document.quality.get("readable") or not document.quality.get("pages"):
        raise HTTPException(status.HTTP_409_CONFLICT, "This PDF can't be opened")
    return bid, document


@router.delete(
    "/{tender_id}/bids/{bid_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_bid_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    user: Officer,
) -> None:
    """Remove a file uploaded by mistake, with the documents inside it. Not once the bidder's
    result is final. The audit log keeps its name and fingerprint."""
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status not in DELETABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This bid is already {bid.status.value}")
    document = await session.get(Document, document_id, with_for_update=True)
    if document is None or document.bid_id != bid.id or document.tender_id != tender_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bid document not found")
    if document.part_of is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Change the pages of the merged file")
    key = document.storage_key
    inside = await parts_of(session, document)
    record_audit(
        session,
        action="document.deleted",
        entity_type="document",
        entity_id=document.id,
        actor=user,
        before={
            "bid_id": str(bid.id),
            "filename": document.original_filename,
            "sha256": document.sha256,
            "doc_type": document.doc_type,
            "parts": [part_key(p.doc_type, p.page_from, p.page_to) for p in inside],
        },
    )
    await session.delete(document)  # the database deletes the parts with it
    bid.verification_dirty = True
    await session.commit()
    if is_draft_file(key):
        return  # the file belongs to a tender draft (Create tender): it stays for the draft
    try:
        await asyncio.to_thread(storage.delete, key)
    except Exception:  # the file is already gone for everyone; only its bytes are left over
        log.exception("could not delete stored file %s", key)


@router.get("/{tender_id}/documents", response_model=list[DocumentRead])
async def list_documents(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
    bid_id: uuid.UUID | None = None,
) -> list[Document]:
    tender = await get_tender_for(session, user, tender_id)
    query = (
        select(Document)
        # bidders' private pre-check files never appear in the officer's lists
        .where(Document.tender_id == tender.id, Document.precheck_id.is_(None))
        .order_by(Document.created_at, Document.page_from.nulls_first(), Document.id)
    )
    if bid_id is not None:
        query = query.where(Document.bid_id == bid_id)
    return list(await session.scalars(query))
