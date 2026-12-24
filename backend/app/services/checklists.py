"""A tender's verification checklist: the draft officers edit and the confirmed versions."""

import asyncio
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from pypdfium2 import PdfiumError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.pages import page_texts
from app.criteria.checks import validate_params
from app.models import Criterion, Document, DocumentStatus, Tender, TenderChecklist, User
from app.services.audit import record_audit
from app.services.criteria import tender_facts
from app.services.storage import Storage

SOURCE_TYPES = frozenset({"nit", "dtp", "corrigendum"})
SUGGESTED_REFERENCE = "Suggested page"
CLAUSE_PAGES = 35  # the conditions for bidders are among a DTP's first pages
CLAUSE_CUES = {
    "LICENCE": r"valid electrical contractor licen[cs]e",
    "REG": r"valid registered electrical contractor",
    "FEE": r"tender fees? should be paid",
    "EMD": r"earnest money.{0,80}(?:paid|payment)",
    "WORK": r"(?:completed|completion of).{0,45}similar (?:type of )?work",
}


async def lock_tender(session: AsyncSession, tender: Tender) -> None:
    await session.execute(
        select(Tender)
        .where(Tender.id == tender.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def active_checklist(session: AsyncSession, tender_id: uuid.UUID) -> TenderChecklist | None:
    return await session.scalar(
        select(TenderChecklist).where(
            TenderChecklist.tender_id == tender_id,
            TenderChecklist.superseded_at.is_(None),
        )
    )


async def boq_documents(session: AsyncSession, tender_id: uuid.UUID) -> list[Document]:
    """The tender's own blank BOQ. Never a bidder's priced one."""
    query = select(Document).where(
        Document.tender_id == tender_id,
        Document.bid_id.is_(None),
        Document.precheck_id.is_(None),
        Document.doc_type == "boq",
        Document.status == DocumentStatus.PROCESSED,
    )
    return list(await session.scalars(query.order_by(Document.created_at)))


async def source_documents(session: AsyncSession, tender_id: uuid.UUID) -> list[Document]:
    return list(
        await session.scalars(
            select(Document)
            .where(
                Document.tender_id == tender_id,
                Document.bid_id.is_(None),
                Document.precheck_id.is_(None),
                Document.doc_type.in_(SOURCE_TYPES),
                Document.content_type == "application/pdf",
            )
            .order_by(Document.id)
        )
    )


def source_manifest(documents: list[Document]) -> list[dict[str, str | None]]:
    return [
        {
            "id": str(doc.id),
            "filename": doc.original_filename,
            "sha256": doc.sha256,
            "doc_type": doc.doc_type,
        }
        for doc in documents
    ]


async def require_current_checklist(
    session: AsyncSession,
    tender: Tender,
    checklist: TenderChecklist | None,
) -> TenderChecklist:
    if checklist is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Confirm the tender checklist first")
    if checklist.sources != source_manifest(await source_documents(session, tender.id)):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The tender documents changed. Confirm the checklist again."
        )
    return checklist


def snapshot(c: Criterion) -> dict[str, Any]:
    return {
        "code": c.code,
        "title": c.title,
        "check": c.check,
        "params": c.params,
        "evidence_doc_types": c.evidence_doc_types,
        "rule_text": c.rule_text,
        "clause": c.clause,
        "mandatory": c.mandatory,
    }


async def draft_criteria(session: AsyncSession, tender: Tender) -> list[Criterion]:
    query = (
        select(Criterion)
        .where(Criterion.tender_id == tender.id, Criterion.checklist_id.is_(None))
        .order_by(Criterion.sort_order, Criterion.code)
    )
    return list(await session.scalars(query))


def _incomplete(c: Criterion) -> bool:
    """A check that has a value the officer must still give."""
    p = c.params
    if c.check in ("tender_fee", "earnest_money") and p.get("required_amount") is None:
        return True
    if c.check == "earnest_money" and p.get("exemption_allowed") not in ("yes", "no"):
        return True
    if c.check == "pwd_registration":
        return not p.get("required_class")
    if c.check == "required_documents":
        return not c.evidence_doc_types
    if c.check in ("verified_experience", "similar_works"):
        routes = ("one_work_percent", "two_works_percent", "three_works_percent")
        return not p.get("similar_work_definition") or all(p.get(r) is None for r in routes)
    return False


async def confirm_version(
    session: AsyncSession,
    tender: Tender,
    user: User,
    bid_submission_end: datetime | None,
) -> TenderChecklist:
    """Freeze the draft as a new version, or return the active one if nothing changed.
    The caller holds the tender lock and commits."""
    draft = await draft_criteria(session, tender)
    if not any(c.mandatory for c in draft):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Add a mandatory check first")
    documents = await source_documents(session, tender.id)
    source_ids = {str(doc.id) for doc in documents}
    for criterion in draft:
        # A clause is optional, but if there is one it must point at a tender document.
        if criterion.clause and str(criterion.clause.get("document_id")) not in source_ids:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"{criterion.title}: the clause must point to a tender document",
            )
        problems = validate_params(criterion.check, criterion.params)
        if problems or _incomplete(criterion):
            reason = "; ".join(problems) or "fill in the missing values"
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{criterion.title}: {reason}"
            )
    sources = source_manifest(documents)
    if bid_submission_end is not None:
        tender.bid_submission_end = bid_submission_end
    facts = tender_facts(tender)
    values = {
        "estimated_cost": str(facts.estimated_cost),
        "completion_months": facts.completion_months,
        "bid_end": facts.bid_end.isoformat() if facts.bid_end else None,
        "closing_at": facts.closing_at.astimezone(UTC).isoformat() if facts.closing_at else None,
    }
    if facts.completion_days is not None:
        values["completion_days"] = facts.completion_days
    active = await active_checklist(session, tender.id)
    if active and active.sources == sources and active.tender_values == values:
        prior = await session.scalars(
            select(Criterion)
            .where(Criterion.checklist_id == active.id)
            .order_by(Criterion.sort_order, Criterion.code)
        )
        if [snapshot(c) for c in draft] == [snapshot(c) for c in prior]:
            return active
    now = datetime.now(UTC)
    if active is not None:
        active.superseded_at = now
        await session.flush()
    checklist = TenderChecklist(
        tender_id=tender.id,
        version=active.version + 1 if active else 1,
        sources=sources,
        tender_values=values,
        confirmed_by_id=user.id,
        confirmed_at=now,
    )
    session.add(checklist)
    await session.flush()
    for criterion in draft:
        criterion.needs_verification = False
        session.add(
            Criterion(
                tender_id=tender.id,
                checklist_id=checklist.id,
                **snapshot(criterion),
                method=criterion.method,
                source=criterion.source,
                sort_order=criterion.sort_order,
                needs_verification=False,
                nit_evidence=criterion.nit_evidence,
            )
        )
    record_audit(
        session,
        action="checklist.confirmed",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={
            "checklist_id": str(checklist.id),
            "version": checklist.version,
            "sources": sources,
            "tender_values": values,
        },
    )
    return checklist


def _find_pages(data: bytes) -> dict[str, int]:
    try:
        texts = page_texts(data, 1, CLAUSE_PAGES)
    except PdfiumError:  # damaged: no suggestions
        return {}
    matches: dict[str, int] = {}
    for page, raw in texts.items():
        text = " ".join(raw.lower().split())
        for code, cue in CLAUSE_CUES.items():
            if code not in matches and re.search(cue, text):
                matches[code] = page
    return matches


async def suggest_clauses(
    storage: Storage,
    documents: list[Document],
) -> dict[str, dict[str, str | int]]:
    """Suggest pages to review. The officer chooses the applicable published clauses."""
    suggestions: dict[str, dict[str, str | int]] = {}
    priority = {"dtp": 0, "nit": 1, "corrigendum": 2}
    for document in sorted(documents, key=lambda doc: priority.get(doc.doc_type or "", 3)):
        if document.status is not DocumentStatus.PROCESSED:
            continue
        data = await asyncio.to_thread(storage.read, document.storage_key)
        pages = await asyncio.to_thread(_find_pages, data)
        for code, page in pages.items():
            suggestions.setdefault(
                code,
                {
                    "document_id": str(document.id),
                    "page": page,
                    "reference": SUGGESTED_REFERENCE,
                },
            )
    return suggestions
