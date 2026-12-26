"""A tender from its uploaded papers: what they say, checked by the officer, then saved."""

import asyncio
import re
import secrets
import uuid
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Invalid
from app.infrastructure.ai.llm import LLMClient
from app.infrastructure.storage.s3 import Storage
from app.models import Document, Tender, User
from app.modules.documents.upload import store_upload
from app.modules.jobs.service import JobQueue
from app.modules.tenders.facts import IST
from app.modules.tenders.locking import lock_tender
from app.modules.tenders.paper_facts import PaperFacts, locate
from app.modules.tenders.papers import (
    Paper,
    check_papers,
    document_types,
    read_papers,
    set_kinds,
)
from app.modules.tenders.regions import guess_region
from app.modules.tenders.schemas import (
    FoundValue,
    PaperRead,
    PapersRead,
    TenderCreate,
)
from app.modules.tenders.service import _new_tender, same_reference
from app.modules.tenders.tender_details import fill_missing
from app.modules.tenders.tender_facts import TenderFacts
from app.services.access import can_access_department
from app.services.audit import record_audit


def _check_typed(officer: dict[str, Any]) -> None:
    """What the officer typed, checked with a plain message for each kind of mistake."""
    names = {"estimated_cost": "Estimated cost", "emd": "Earnest money"}
    for key, name in names.items():
        if key in officer and not re.fullmatch(r"[0-9]{1,14}(\.[0-9]{1,2})?", officer[key]):
            raise Invalid(
                f"{name}: give the amount in rupees, for example 7,82,88,775",
            )
    if "bid_end" in officer:
        try:
            datetime.fromisoformat(officer["bid_end"])
        except ValueError:
            raise Invalid("Bid closing: give a date and time") from None


async def read_tender_papers(
    session: AsyncSession, user: User, llm: LLMClient | None, files: list[UploadFile]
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


async def upload_tender(
    session: AsyncSession,
    storage: Storage,
    queue: JobQueue,
    user: User,
    llm: LLMClient | None,
    files: list[UploadFile],
    kinds: list[str] | None = None,
    reviewed: bool = False,
    reference_no: str | None = None,
    title: str | None = None,
    estimated_cost: str | None = None,
    emd_amount: str | None = None,
    bid_submission_end: str | None = None,
    completion_months: str | None = None,
    department_id: uuid.UUID | None = None,
    region: str | None = None,
) -> Tender:
    """Upload tender: a tender from its papers (notice, DTP, BOQ: separate files or one PDF),
    which become its documents. A PDF that holds several of them is stored once.

    The details are the ones the officer checked on the screen. If they were not checked
    (reviewed is false), they are read from the files' text by code (paper_facts.py), and
    what is still missing by the AI, whose answer is checked against the text
    (tender_details.py).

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
            raise Invalid("Completion period: give whole months")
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
        raise Invalid(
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
        raise Conflict(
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
        raise Invalid(said) from None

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
