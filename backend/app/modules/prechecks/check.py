"""The pre-submission checklist for a bidder.

Same AI reading (step 5) and the very same rules as the officer's evaluation (step 7), so a
bidder who gets READY here is checked exactly as the officer will check them. The output is
written for the bidder: what is wrong, on which file, and what to do about it.

What only a person or the AI's comparison of the whole file can settle stays UNCLEAR here: an
exemption, or a requirement in the tender's own words. Only mandatory requirements count, as
for the officer.

    READY          every criterion met, no file problem, nothing missing
    CHECK_NEEDED   nothing wrong found, but something couldn't be confirmed (UNCLEAR)
    FIX_NEEDED     a criterion fails, a document is missing, or a file has a problem
    STILL_READING  some files are still being read; check again in a moment
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.criteria.checks import TenderFacts, validate_params
from app.criteria.doc_types import load_document_types
from app.criteria.rules import FIELDS_USED, BidFacts, DocFacts, Outcome, evaluate
from app.criteria.template import load_template
from app.criteria.verification import (
    CHECK_EXEMPTION,
    CHECK_YOURSELF,
    CORRECT_DATE,
    CORRECT_DATE_OR_PASS,
    verify,
)
from app.infrastructure.ai.llm import LLMClient
from app.models import (
    Company,
    Criterion,
    Document,
    DocumentStatus,
    Precheck,
    ResultStatus,
    Tender,
    TenderChecklist,
)
from app.modules.checklists.versions import active_checklist, is_incomplete
from app.modules.evaluation.facts import checklist_tender_facts
from app.modules.evaluation.results import criteria_of, needs_checklist
from app.modules.tenders.facts import tender_facts
from app.pipelines.similar_work import judge_similar_works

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


# What the rules tell the officer to do -> what a bidder can do instead. In this order: the
# second is the start of the first.
IN_BIDDER_WORDS = {
    CORRECT_DATE_OR_PASS: "ask the department to confirm it",
    CORRECT_DATE: "ask the department to correct it",
    CHECK_EXEMPTION: "The officer will decide whether the exemption",
    CHECK_YOURSELF: "The officer will judge this. Read the requirement and check it yourself",
}
NOT_SETTLED = "The department has not given all details of this requirement yet. Check again later"
PAYMENTS = {"tender_fee": "tender_fee_receipt", "earnest_money": "emd_receipt"}


@dataclass(frozen=True)
class Requirements:
    """What a tender asks for, as the officer will check it."""

    criteria: list[Criterion]
    values: TenderFacts
    checklist: TenderChecklist | None  # the confirmed version in force
    bid_by_bid: bool  # checked with `verify` (a checklist), not `evaluate` (the old way)

    def settled(self, criterion: Criterion) -> bool:
        """False: a draft with a value that the officer must still give."""
        return self.checklist is not None or not (
            is_incomplete(criterion) or validate_params(criterion.check, criterion.params)
        )


async def requirements_of(session: AsyncSession, tender: Tender) -> Requirements:
    checklist = await active_checklist(session, tender.id)
    criteria = await _criteria(session, tender, checklist)
    return Requirements(
        criteria,
        checklist_tender_facts(checklist) if checklist else tender_facts(tender),
        checklist,
        checklist is not None or needs_checklist(criteria),
    )


async def _criteria(
    session: AsyncSession, tender: Tender, checklist: TenderChecklist | None
) -> list[Criterion]:
    """The checklist that the officer uses: the confirmed version in force, or the draft if
    none is confirmed. A tender keeps its older versions too; they are not shown. If the
    officer hasn't set any criteria yet, the template's (built in memory, never saved), so
    bidders can still check against the standard rules."""
    saved = await criteria_of(session, tender, checklist.id if checklist else None)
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


def _only_the_label_says(d: Document) -> bool:
    """A kind of paper that the AI doesn't know (an affidavit, a site visit report): it can
    only answer "other", so what the bidder calls it counts."""
    return d.doc_type is not None and d.doc_type not in load_document_types()


def _doc_facts(d: Document) -> DocFacts:
    """As the officer's evaluation has them (app/modules/evaluation/facts.py), without what an
    officer answers."""
    extracted = d.extracted or {}
    labelled = _only_the_label_says(d)
    processed = d.status is DocumentStatus.PROCESSED
    fields = dict(extracted.get("fields") or {})
    if "work_order_number" in fields:
        fields["work_reference"] = fields["work_order_number"]
    if processed:
        fields["reviewed_document"] = {"value": True, "page": None, "confidence": 1.0}
    return DocFacts(
        document_id=str(d.id),
        filename=d.original_filename,
        doc_type=d.doc_type if labelled else extracted.get("doc_type") or d.doc_type,
        fields=fields,
        read=bool(extracted.get("fields") or extracted.get("doc_type") or (labelled and processed)),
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
    strange = any("but looks like" in issue for issue in extracted.get("issues") or [])
    if strange and not _only_the_label_says(d):
        flags.append("LOOKS_LIKE_ANOTHER_DOCUMENT")
    if d.status is DocumentStatus.PROCESSED and not extracted and not problem:
        flags.append("NOT_READ")
    return flags


def _outcome(asked: Requirements, c: Criterion, facts: BidFacts, complete: bool) -> Outcome:
    """The officer's answer, in words for the bidder."""
    low = get_settings().ai_low_confidence
    if not asked.bid_by_bid:
        return evaluate(c.check, c.params, asked.values, facts, low)
    if not asked.settled(c):
        return Outcome(ResultStatus.UNCLEAR, NOT_SETTLED)
    outcome = verify(c, asked.values, facts, complete, low)
    for officer, bidder in IN_BIDDER_WORDS.items():
        outcome.reason = outcome.reason.replace(officer, bidder)
    return outcome


def _missing(c: Criterion, outcome: Outcome, present: set[str | None]) -> set[str]:
    """The files to add for one requirement."""
    if outcome.status is ResultStatus.NOT_APPLICABLE:
        return set()
    if c.check in PAYMENTS:
        # One paper of several is enough (a receipt, an exemption, one page for both payments)
        return {PAYMENTS[c.check]} if outcome.reason.startswith("No file found") else set()
    return {kind for kind in c.evidence_doc_types if kind not in present}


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
    asked = await requirements_of(session, tender)
    criteria = asked.criteria

    facts = BidFacts(company.name, company.pan, [_doc_facts(d) for d in documents])
    await judge_similar_works(session, llm, criteria, [facts])
    # re-read: the AI's similar-work answers were just saved on the documents
    facts = BidFacts(company.name, company.pan, [_doc_facts(d) for d in documents])

    flags: dict[str, list[str]] = {str(d.id): _file_flags(d) for d in documents}
    reading = [
        d.original_filename
        for d in documents
        if d.status in (DocumentStatus.UPLOADED, DocumentStatus.PROCESSING)
    ]
    present = {f.doc_type for f in facts.documents}
    results = []
    statuses: set[ResultStatus] = set()  # of the mandatory requirements
    missing: set[str] = set()
    for c in criteria:
        outcome = _outcome(asked, c, facts, complete=not reading)
        mandatory = c.mandatory is not False  # a template's criterion, never saved, has None
        if mandatory:
            statuses.add(outcome.status)
            missing |= _missing(c, outcome, present)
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
                "mandatory": mandatory,
                "status": outcome.status.value,
                "reason": outcome.reason,
                "evidence": outcome.evidence,
            }
        )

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
    serious = any(f in SERIOUS for fl in flags.values() for f in fl)
    if reading:
        overall = "STILL_READING"
    elif not documents or ResultStatus.NOT_MET in statuses or missing or serious:
        overall = "FIX_NEEDED"
    elif ResultStatus.UNCLEAR in statuses or any(flags.values()):
        overall = "CHECK_NEEDED"
    else:
        overall = "READY"

    result = {
        "overall": overall,
        "criteria": results,
        "documents": file_view,
        "missing_documents": sorted(missing),
        "still_reading": reading,
        "criteria_source": "tender" if criteria and criteria[0].id else "template",
    }
    precheck.result = result
    precheck.checked_at = datetime.now(UTC)
    return result
