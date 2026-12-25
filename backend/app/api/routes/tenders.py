"""Tenders, the bids on them, and their uploaded documents.

POST /api/v1/tenders                                    create (officer, admin)
POST /api/v1/tenders/read-papers                        the details found in a new tender's
                                                        papers, to check first (saves nothing)
POST /api/v1/tenders/upload                             a tender from its papers (notice, DTP,
                                                        BOQ: separate files or one PDF)
GET  /api/v1/tenders                                    list, filter by work_category/status
GET  /api/v1/tenders/{id}                               one tender
PUT  /api/v1/tenders/{id}/region                        set or change its PWD region
POST /api/v1/tenders/{id}/bids                          record a bidder (officer, admin)
GET  /api/v1/tenders/{id}/bids                          bids on the tender
DELETE /api/v1/tenders/{id}/bids/{bid_id}               remove a bidder and all its files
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

from app.ai.doc_types import load_document_types
from app.ai.llm import LLMClient, get_bidder_llm, get_llm
from app.ai.paper_facts import PaperFacts, locate
from app.ai.tender_details import fill_missing
from app.ai.tender_facts import TenderFacts
from app.api.deps import require_roles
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
    FoundValue,
    PaperRead,
    PapersRead,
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
from app.services.reuse import keep_readings
from app.services.storage import Storage, get_storage, is_draft_file
from app.services.tender_papers import (
    Paper,
    check_papers,
    document_types,
    read_papers,
    set_kinds,
)
from app.services.uploads import PDF, XLS, XLSX
from app.tender_docs.values import IST

log = logging.getLogger(__name__)
router = APIRouter(prefix="/tenders", tags=["tenders"])

Staff = Annotated[
    User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER, UserRole.EVALUATOR))
]
Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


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


@router.post("/read-papers", response_model=PapersRead)
async def read_tender_papers(
    session: SessionDep,
    user: Officer,
    llm: Annotated[LLMClient | None, Depends(get_llm)],
    files: Annotated[list[UploadFile], File()],
) -> PapersRead:
    """Upload tender, first step: what each file contains and the tender's details found in
    them, each with the file, page and words it came from. Nothing is saved: the officer
    checks and corrects the details, then sends them with the files to /tenders/upload."""
    papers = await asyncio.to_thread(check_papers, files)
    read = await asyncio.to_thread(read_papers, papers)
    facts = read.facts
    for name in await fill_missing(llm, facts, read.first_pages):
        locate(facts, name, read.pages)
    _drop_misread(facts)
    values = {}
    for name, value in facts.values.items():
        file, page = facts.places.get(name, (None, None))
        values[name] = FoundValue(value=str(value), quote=facts.quotes[name], file=file, page=page)
    reference = facts.values.get("reference_no")
    existing = None
    if reference:
        existing = await session.scalar(select(Tender).where(same_reference(reference)))
    same_files = None if existing else await _tender_with(session, user, papers)
    return PapersRead(
        files=[
            PaperRead(
                name=p.name,
                position=p.position,
                kinds=p.kinds,
                kinds_found=p.kinds_found,
                pages=p.page_count,
                scanned_pages=p.scanned_pages,
                readable=p.readable,
            )
            for p in papers
        ],
        values=values,
        region=guess_region(facts.values.get("title"), read.words),
        several_works=facts.several_works,
        duplicate=_known(existing, user) if existing else None,
        same_files=_known(same_files, user) if same_files else None,
    )


def _known(existing: Tender, user: User) -> dict[str, str | None]:
    """A tender that is already there; its id only if this user may open it."""
    mine = can_access_department(user, existing.department_id)
    return {
        "reference_no": existing.reference_no,
        "tender_id": str(existing.id) if mine else None,
    }


async def _tender_with(session: AsyncSession, user: User, papers: list[Paper]) -> Tender | None:
    """The newest tender this user may open that was made from one of these files already
    (perhaps under another reference)."""
    query = (
        select(Tender)
        .join(Document, Document.tender_id == Tender.id)
        .where(
            Document.bid_id.is_(None),
            Document.sha256.in_([p.checked.sha256 for p in papers]),
        )
        .order_by(Tender.created_at.desc())
    )
    tenders = await session.scalars(query)
    return next((t for t in tenders if can_access_department(user, t.department_id)), None)


def _drop_misread(facts: PaperFacts) -> None:
    """A misread value must not stop the upload: the officer sees it empty and fills it in."""
    cost, emd = facts.values.get("estimated_cost"), facts.values.get("emd")
    wrong = set()
    if cost and emd and Decimal(str(emd)) > Decimal(str(cost)):
        wrong.add("emd")
    end = facts.values.get("bid_end")
    if end and not 1990 <= int(str(end)[:4]) <= datetime.now(IST).year + 20:
        wrong.add("bid_end")
    for name in wrong:
        for found in (facts.values, facts.quotes, facts.places):
            found.pop(name, None)


def _changed(name: str, sent: Any, found: Any) -> bool:
    """Is what the officer sent another value than the one read from the papers?"""
    if found is None or sent is None:
        return bool(found != sent)
    if name in ("estimated_cost", "emd"):
        return Decimal(str(sent)) != Decimal(str(found))
    if name == "bid_end":
        return _closing(str(sent)) != _closing(str(found))
    return " ".join(str(sent).split()) != " ".join(str(found).split())


def _closing(end: str) -> datetime:
    """A date alone closes at 5 pm, the usual Mahatenders practice."""
    closing = datetime.fromisoformat(end + ("T17:00" if len(end) == 10 else ""))
    return closing if closing.tzinfo else closing.replace(tzinfo=IST)


@router.post("/upload", response_model=TenderRead, status_code=status.HTTP_201_CREATED)
async def upload_tender(
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    llm: Annotated[LLMClient | None, Depends(get_llm)],
    files: Annotated[list[UploadFile], File()],
    # What each file contains, in the same order: "notice", "notice,dtp"... None: found here
    kinds: Annotated[list[str] | None, Form()] = None,
    # True: the officer has seen the details read from the files (POST /tenders/read-papers),
    # so what is sent is final and an empty one stays empty. False: read from the files, and
    # what is sent is used instead.
    reviewed: Annotated[bool, Form()] = False,
    reference_no: Annotated[str | None, Form()] = None,
    title: Annotated[str | None, Form()] = None,
    estimated_cost: Annotated[str | None, Form()] = None,
    emd_amount: Annotated[str | None, Form()] = None,
    bid_submission_end: Annotated[str | None, Form()] = None,  # ISO date-time, India time
    completion_months: Annotated[str | None, Form()] = None,
    department_id: Annotated[uuid.UUID | None, Form()] = None,
    region: Annotated[str | None, Form()] = None,
) -> Tender:
    """Upload tender: a tender from its papers (notice, DTP, BOQ: separate files or one PDF),
    which become its documents. A PDF that holds several of them is stored once.

    The details are the ones the officer checked on the screen. If they were not checked
    (reviewed is false), they are read from the files' text by code (app/ai/paper_facts.py),
    and what is still missing by the AI, whose answer is checked against the text
    (app/ai/tender_details.py).

    Without a reference the tender gets UPLOAD-<date-time>-<4 letters>; without a name of work,
    the file's name. Only the estimated cost has no stand-in: 422 {code: "no_cost"} asks for
    it."""
    # Every file is checked before anything is saved: a bad file leaves no half-made tender.
    papers = await asyncio.to_thread(check_papers, files)
    papers_read = await asyncio.to_thread(read_papers, papers)
    facts = papers_read.facts
    if kinds is not None:
        set_kinds(papers, files, kinds)
    doc_types = document_types(papers)
    typed = {
        "reference_no": reference_no,
        "title": title,
        "estimated_cost": (estimated_cost or "").replace(",", ""),
        "emd": (emd_amount or "").replace(",", ""),
        "bid_end": bid_submission_end,
        "completion_months": completion_months,
    }
    sent: dict[str, Any] = {k: " ".join(v.split()) for k, v in typed.items() if v and v.strip()}
    if "completion_months" in sent:
        if not re.fullmatch(r"[0-9]{1,3}", sent["completion_months"]):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Completion period: give whole months"
            )
        sent["completion_months"] = int(sent["completion_months"])
    by_ai: list[str] = []
    model = None
    if not reviewed:
        # What was sent need not be asked of the AI
        known = TenderFacts(values={**facts.values, **sent})
        by_ai = await fill_missing(llm, known, papers_read.first_pages)
        model = known.model
        facts.values |= {k: known.values[k] for k in by_ai}
        facts.quotes |= known.quotes
        for name in by_ai:
            locate(facts, name, papers_read.pages)
    _check_typed(sent)
    _drop_misread(facts)
    read = sent if reviewed else {**facts.values, **sent}

    cost = read.get("estimated_cost")
    if cost in (None, ""):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"code": "no_cost",
             "message": "The estimated cost is missing. Type it, or add the notice or DTP "
                        "that gives it."},
        )  # fmt: skip
    reference = read.get("reference_no") or (
        # The last part keeps two uploads of the same second apart
        f"UPLOAD-{datetime.now(IST):%Y%m%d-%H%M%S}-{secrets.token_hex(2).upper()}"
    )
    existing = await session.scalar(select(Tender).where(same_reference(reference)))
    if existing is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            {"code": "duplicate", **_known(existing, user),
             "message": f"A tender with the reference {existing.reference_no} is already in "
                        "Tenders."},
        )  # fmt: skip
    title = read.get("title") or Path(papers[0].name or "Tender").stem
    region = (region or "").strip() or None
    try:
        body = TenderCreate(
            reference_no=reference[:100],
            title=title[:500] if len(title) >= 3 else f"Tender {title}",
            estimated_cost=Decimal(str(cost)),
            emd_amount=Decimal(str(read["emd"])) if read.get("emd") is not None else None,
            bid_submission_end=_closing(str(read["bid_end"])) if read.get("bid_end") else None,
            completion_months=read.get("completion_months"),
            # The officer's choice, else the region whose districts the papers name
            region=region if region or reviewed else guess_region(title, papers_read.words),
            department_id=department_id,
        )
    except ValidationError as exc:
        # In words for the officer, not pydantic's own text
        said = "; ".join(str(e["msg"]).removeprefix("Value error, ") for e in exc.errors())
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, said) from None

    tender = await _new_tender(session, body, user)
    # Where each value came from, for anyone who wants to check it later. A value the officer
    # changed (or cleared: "") is theirs: the program never corrects it (paper_values.py).
    contents = {p.name: p.kinds for p in papers}
    by_officer = {k: v for k, v in sent.items() if _changed(k, v, facts.values.get(k))}
    if reviewed:
        by_officer |= {k: "" for k in facts.values if k not in sent}
    tender.details = {
        **(tender.details or {}),
        "read_from_files": {
            "values": facts.values,
            "quotes": facts.quotes,
            "places": {k: {"file": f, "page": p} for k, (f, p) in facts.places.items()},
            "by": "text patterns",
            "by_ai": by_ai,
            "model": model,
        },
        "typed_by_officer": by_officer,
        "papers": contents,
    }
    record_audit(
        session, action="tender.files_read", entity_type="tender", entity_id=tender.id,
        actor=user,
        after={"files": contents, "read": facts.values, "quotes": facts.quotes,
               "typed": by_officer, "reviewed": reviewed},
    )  # fmt: skip
    await session.commit()
    await session.refresh(tender)
    for paper, doc_type in zip(papers, doc_types, strict=True):
        await lock_tender(session, tender)
        await store_upload(
            session=session, storage=storage, queue=queue, user=user, tender=tender, bid=None,
            file=paper.upload, doc_type=doc_type,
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


@router.delete("/{tender_id}/bids/{bid_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bid(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    user: Officer,
) -> None:
    """Remove a bidder from the tender with all its files, answers, results, signatures and
    shortfall. Not once its result is final. The audit log keeps the bidder's name and its files'
    names and fingerprints; what the AI read is kept for when the same files are uploaded again."""
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    bid = await get_bid_for(session, user, tender_id, bid_id)
    await session.refresh(bid, with_for_update=True)
    if bid.status not in DELETABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This bid is already {bid.status.value}")
    query = select(Document).where(Document.bid_id == bid.id).order_by(Document.created_at)
    documents = list(await session.scalars(query.with_for_update()))
    files = [d for d in documents if d.part_of is None]
    keys = [d.storage_key for d in files]
    company = await session.get(Company, bid.company_id)
    record_audit(
        session,
        action="bid.deleted",
        entity_type="bid",
        entity_id=bid.id,
        actor=user,
        before={
            "tender_id": str(tender.id),
            "company": company.name if company else None,
            "official_bid_id": bid.official_bid_id,
            "status": bid.status.value,
            "files": [{"filename": d.original_filename, "sha256": d.sha256} for d in files],
        },
    )
    await keep_readings(session, documents)
    await session.delete(bid)  # the database deletes everything that belongs to it
    await session.commit()
    await _delete_stored(storage, keys)


async def _delete_stored(storage: Storage, keys: list[str]) -> None:
    """The bytes of files whose rows are already deleted."""
    for key in keys:
        if is_draft_file(key):
            continue  # the file belongs to a tender draft (Create tender): it stays for the draft
        try:
            await asyncio.to_thread(storage.delete, key)
        except Exception:  # already gone for everyone; only its bytes are left over
            log.exception("could not delete stored file %s", key)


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
    # The checklist comes next: read the tender papers for it while the files are processed.
    if tender_llm is not None:
        await lock_tender(session, tender)  # store_upload committed: two uploads, one reading
        values = await checklist_ahead.start(session, tender)
        full = await checklist_ahead.start_full(session, tender)
        await session.commit()
        for job in (values, full):
            if job is not None:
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
    result is final. The audit log keeps its name and fingerprint, and what the AI read in it
    is kept for when the same file is uploaded again."""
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
    await keep_readings(session, [document, *inside])  # the same file may be uploaded again
    await session.delete(document)  # the database deletes the parts with it
    bid.verification_dirty = True
    await session.commit()
    await _delete_stored(storage, [key])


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
