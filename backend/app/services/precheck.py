"""The pre-submission checklist for a bidder.

Same AI reading (step 5) and the very same rules as the officer's evaluation (step 7), so a
bidder who gets READY here is checked exactly as the officer will check them. The output is
written for the bidder: what is wrong, on which file, and what to do about it.

    READY          every criterion met, no file problem, nothing missing
    CHECK_NEEDED   nothing wrong found, but something couldn't be confirmed (UNCLEAR)
    FIX_NEEDED     a criterion fails, a document is missing, or a file has a problem
    STILL_READING  some files are still being read; check again in a moment
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient
from app.ai.similar_work import judge_similar_works
from app.core.config import get_settings
from app.criteria.rules import FIELDS_USED, BidFacts, DocFacts, evaluate
from app.criteria.template import load_template
from app.models import Company, Criterion, Document, DocumentStatus, Precheck, ResultStatus, Tender
from app.services.criteria import tender_facts

# What each flag means for the bidder, and what to do. Keys are stable codes for the frontend.
ADVICE = {
    "EXPIRED_BEFORE_BID_END": "This certificate expires before the bid end date. Renew it and "
    "upload the renewed copy.",
    "BLURRY_SCAN": "Parts of this scan can't be read. Upload a clear scan (at least 200 dpi, "
    "straight, not a photo of a screen).",
    "UNREADABLE_VALUES": "Some details in this file can't be read clearly. Check that the "
    "right page is included and legible.",
    "PASSWORD_PROTECTED": "This PDF is password-protected. Upload a copy without a password.",
    "CORRUPT_FILE": "This file can't be opened. Save or scan it again and re-upload.",
    "LOOKS_LIKE_ANOTHER_DOCUMENT": "You labelled this file as one document type, but it looks "
    "like another. Check that it is the document you meant.",
    "NOT_READ": "This file couldn't be read automatically. Make sure it is the right document.",
}
SERIOUS = {"EXPIRED_BEFORE_BID_END", "BLURRY_SCAN", "PASSWORD_PROTECTED", "CORRUPT_FILE"}
VALIDITY_CHECKS = {"licence_valid", "supervisor_certificate", "pwd_registration"}


async def tender_criteria(session: AsyncSession, tender: Tender) -> list[Criterion]:
    """The tender's criteria, or, if the officer hasn't set any yet, the template's (built in
    memory, never saved) so bidders can still check against the standard rules."""
    saved = list(
        await session.scalars(
            select(Criterion)
            .where(Criterion.tender_id == tender.id)
            .order_by(Criterion.sort_order, Criterion.code)
        )
    )
    if saved:
        return saved
    template = load_template(tender.work_category)
    if template is None:
        return []
    return [
        Criterion(
            code=c.code,
            title=c.title,
            check=c.check,
            method=c.method,
            params=template.params_for(c),
            evidence_doc_types=c.evidence,
            sort_order=i,
        )
        for i, c in enumerate(template.criteria, start=1)
    ]


def _doc_facts(d: Document) -> DocFacts:
    extracted = d.extracted or {}
    return DocFacts(
        document_id=str(d.id),
        filename=d.original_filename,
        doc_type=extracted.get("doc_type") or d.doc_type,
        fields=extracted.get("fields") or {},
        read=bool(extracted.get("fields") or extracted.get("doc_type")),
        similar_work=extracted.get("similar_work"),
    )


def _file_flags(d: Document) -> list[str]:
    flags = []
    problem = (d.quality or {}).get("problem")
    if problem == "password_protected":
        flags.append("PASSWORD_PROTECTED")
    elif problem == "corrupt":
        flags.append("CORRUPT_FILE")
    extracted = d.extracted or {}
    doc_type = extracted.get("doc_type") or d.doc_type
    # only details the rules actually use: an unread field nobody checks is not a problem
    unclear = set(extracted.get("low_confidence_fields") or []) & FIELDS_USED.get(
        doc_type or "", set()
    )
    if unclear:
        scanned = any(p.get("source") == "image" for p in extracted.get("pages") or [])
        flags.append("BLURRY_SCAN" if scanned else "UNREADABLE_VALUES")
    if any("but looks like" in issue for issue in extracted.get("issues") or []):
        flags.append("LOOKS_LIKE_ANOTHER_DOCUMENT")
    if d.status is DocumentStatus.PROCESSED and not extracted and not problem:
        flags.append("NOT_READ")
    return flags


async def run_precheck(
    session: AsyncSession, llm: LLMClient | None, precheck: Precheck
) -> dict[str, Any]:
    tender = await session.get(Tender, precheck.tender_id)
    company = await session.get(Company, precheck.company_id)
    assert tender is not None and company is not None
    documents = list(
        await session.scalars(
            select(Document)
            .where(Document.precheck_id == precheck.id)
            .order_by(Document.created_at)
        )
    )
    criteria = await tender_criteria(session, tender)

    facts = BidFacts(company.name, company.pan, [_doc_facts(d) for d in documents])
    await judge_similar_works(session, llm, criteria, [facts])
    # re-read: the AI's similar-work answers were just saved on the documents
    facts = BidFacts(company.name, company.pan, [_doc_facts(d) for d in documents])

    low = get_settings().ai_low_confidence
    values = tender_facts(tender)
    flags: dict[str, list[str]] = {str(d.id): _file_flags(d) for d in documents}
    results = []
    for c in criteria:
        outcome = evaluate(c.check, c.params, values, facts, low)
        if c.check in VALIDITY_CHECKS and outcome.status is ResultStatus.NOT_MET:
            valid_upto, bid_end = outcome.details.get("valid_upto"), outcome.details.get("bid_end")
            if valid_upto and bid_end and valid_upto < bid_end:
                for ev in outcome.evidence:
                    if "EXPIRED_BEFORE_BID_END" not in flags[ev["document_id"]]:
                        flags[ev["document_id"]].append("EXPIRED_BEFORE_BID_END")
        results.append(
            {
                "code": c.code,
                "title": c.title,
                "status": outcome.status.value,
                "reason": outcome.reason,
                "evidence": outcome.evidence,
            }
        )

    present = {f.doc_type for f in facts.documents if f.doc_type}
    needed = {t for c in criteria for t in c.evidence_doc_types}
    missing = sorted(needed - present)
    reading = [
        d.original_filename
        for d in documents
        if d.status in (DocumentStatus.UPLOADED, DocumentStatus.PROCESSING)
    ]

    file_view = [
        {
            "document_id": str(d.id),
            "filename": d.original_filename,
            "doc_type": _doc_facts(d).doc_type,
            "status": d.status.value,
            "flags": [{"code": f, "advice": ADVICE[f]} for f in flags[str(d.id)]],
        }
        for d in documents
    ]
    statuses = {r["status"] for r in results}
    serious = any(f in SERIOUS for fl in flags.values() for f in fl)
    if reading:
        overall = "STILL_READING"
    elif not documents or "NOT_MET" in statuses or missing or serious:
        overall = "FIX_NEEDED"
    elif "UNCLEAR" in statuses or any(flags.values()):
        overall = "CHECK_NEEDED"
    else:
        overall = "READY"

    result = {
        "overall": overall,
        "criteria": results,
        "documents": file_view,
        "missing_documents": missing,
        "still_reading": reading,
        "criteria_source": "tender" if criteria and criteria[0].id else "template",
    }
    precheck.result = result
    precheck.checked_at = datetime.now(UTC)
    return result
