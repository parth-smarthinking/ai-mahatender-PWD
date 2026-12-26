"""What the rules are given about one bid: the facts read from its files and the tender's values."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts, same_firm
from app.models import (
    Bid,
    Document,
    DocumentStatus,
    TenderChecklist,
)
from app.modules.documents.parts import MERGED
from app.modules.evaluation.bid_check import former_names, uploads


def checked_facts(d: Document) -> DocFacts:
    """What the AI read, with the officer's own answers on top (those always win)."""
    usable = d.status is DocumentStatus.PROCESSED
    fields: dict[str, dict[str, Any]] = {}
    similar_work = None
    if usable:
        extracted = d.extracted or {}
        # If the officer says it is another kind of document, the AI's reading doesn't apply.
        if extracted.get("doc_type") == d.doc_type:
            fields.update(extracted.get("fields") or {})
        if d.doc_type == "work_completion_certificate":
            similar_work = extracted.get("similar_work")
            if "work_order_number" in fields:
                fields["work_reference"] = fields["work_order_number"]
        answers = d.reviewed_facts or {}
        page = answers.get("page")
        for name, value in {**(answers.get("fields") or {}), "reviewed_document": True}.items():
            fields[name] = {"value": value, "page": page, "confidence": 1.0}
    return DocFacts(
        str(d.id), d.original_filename, d.doc_type, fields, usable, similar_work=similar_work
    )


async def bid_facts(session: AsyncSession, bid: Bid, *, reviewed: bool = False) -> BidFacts:
    documents = await session.scalars(
        select(Document)
        # a merged file is only the holder of the documents in it
        .where(Document.bid_id == bid.id, Document.doc_type.is_distinct_from(MERGED))
        .order_by(Document.created_at, Document.page_from)
    )
    facts = []
    for d in documents:
        if reviewed:
            facts.append(checked_facts(d))
            continue
        extracted = d.extracted or {}
        facts.append(
            DocFacts(
                document_id=str(d.id),
                filename=d.original_filename,
                # what the AI recognised, falling back to the officer's label
                doc_type=extracted.get("doc_type") or d.doc_type,
                fields=extracted.get("fields") or {},
                read=bool(extracted.get("fields") or extracted.get("doc_type")),
                similar_work=extracted.get("similar_work"),
            )
        )
    found = BidFacts(company_name=bid.company.name, company_pan=bid.company.pan, documents=facts)
    files = await uploads(session, bid.id)
    for file in files:
        await session.refresh(file, ["page_notes"])
    low = get_settings().ai_low_confidence
    found.former_names = tuple(
        old for old, new in former_names(files) if same_firm(new, found, low)
    )
    return found


def checklist_tender_facts(checklist: TenderChecklist) -> TenderFacts:
    """The tender values a confirmed checklist was made with (they don't follow later edits)."""
    values = checklist.tender_values
    return TenderFacts(
        Decimal(values["estimated_cost"]),
        date.fromisoformat(values["bid_end"]) if values["bid_end"] else None,
        values["completion_months"],
        datetime.fromisoformat(values["closing_at"]) if values["closing_at"] else None,
        values.get("completion_days"),
    )
