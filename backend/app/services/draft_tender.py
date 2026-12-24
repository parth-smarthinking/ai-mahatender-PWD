"""A tender made with "Create tender" appears in the Tenders section by itself.

One draft = one tender (tenders.draft_id is unique). The first Generate creates the tender;
generating the same draft again updates that tender; approving swaps in the final files.

The tender's values come from the draft's values (exact, no AI). Its documents are rows in
`documents` that point to the draft's own stored files: each file is stored once, and the
draft owns it (storage.is_draft_file), so deleting a tender document never deletes the file.

The documents then go through the same steps as an uploaded tender file (document.inspect),
so the checklist, bidders and verification work exactly as for an uploaded tender.
"""

import hashlib
import re
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, Tender, TenderDraft, TenderDraftVersion, User
from app.models.enums import TenderSource
from app.services.audit import record_audit
from app.services.checklists import lock_tender
from app.services.jobs import new_job
from app.services.regions import guess_region
from app.services.storage import DRAFT_FILES
from app.tender_docs.generate import CONTENT_TYPES
from app.tender_docs.template import TenderTemplate
from app.tender_docs.values import parse_amount, parse_datetime

# Draft document -> document type in the Tenders section
DOC_TYPES = {"dtp": "dtp", "notice": "nit", "boq": "boq"}
# Kept with the tender for people to read (tenders.details["from_draft"]).
DETAIL_FIELDS = (
    "notice_no", "financial_year", "estimate_no", "class_of_contractor", "contractor_class",
    "tender_fee", "security_deposit", "sd_initial", "sd_from_bills", "completion_period",
    "completion_days", "bid_start", "bid_end", "prebid", "opening_at", "financial_opening_at",
    "opening_place",
)  # fmt: skip
_PERIOD = re.compile(r"^\s*(\d{1,4})\s*(day|month|year)s?\s*$", re.IGNORECASE)


class NotReady(Exception):
    """The draft's values can't make a tender (a value missing or unreadable)."""


def completion_months(values: dict[str, Any]) -> int | None:
    """ "6 Months" -> 6, "180 Days" -> 6, "1 Year" -> 12; templates name it differently."""
    months: float | None = None
    if str(values.get("completion_months") or "").strip().isdigit():
        months = int(str(values["completion_months"]).strip())
    elif m := _PERIOD.match(str(values.get("completion_period") or "")):
        count, unit = int(m.group(1)), m.group(2).lower()
        months = {"day": count / 30, "month": count, "year": count * 12}[unit]
    elif str(values.get("completion_days") or "").strip().isdigit():
        months = int(str(values["completion_days"]).strip()) / 30
    if months is None:
        return None
    whole = max(1, round(months))
    return whole if whole <= 120 else None


def _amount(values: dict[str, Any], name: str) -> Decimal | None:
    raw = values.get(name)
    if raw is None or str(raw).strip() == "":
        return None
    try:
        return parse_amount(raw).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _moment(values: dict[str, Any], name: str) -> datetime | None:
    raw = values.get(name)
    if not raw:
        return None
    try:
        return parse_datetime(raw)
    except ValueError:
        return None


def tender_values(values: dict[str, Any]) -> dict[str, Any]:
    """The tender's own columns from the draft's values. NotReady says what is missing."""
    reference = " ".join(str(values.get("estimate_no") or "").split())
    title = " ".join(str(values.get("name_of_work") or "").split())
    cost = _amount(values, "estimated_cost")
    missing = [
        label
        for label, ok in (
            ("estimate number", len(reference) >= 3),
            ("name of work", len(title) >= 3),
            ("estimated cost", cost is not None and cost > 0),
        )
        if not ok
    ]
    if missing:
        raise NotReady("To add it to Tenders, give the " + ", ".join(missing))
    return {
        "reference_no": reference[:100],
        "title": title[:500],
        "estimated_cost": cost,
        "emd_amount": _amount(values, "emd"),
        "bid_submission_end": _moment(values, "bid_end"),
        "completion_months": completion_months(values),
    }


def _details(
    tender: Tender | None, values: dict[str, Any], draft: TenderDraft, version: TenderDraftVersion,
    final: bool,
) -> dict[str, Any]:  # fmt: skip
    kept = {k: values[k] for k in DETAIL_FIELDS if values.get(k) not in (None, "")}
    return {
        **((tender.details or {}) if tender else {}),
        "from_draft": {
            **kept,
            "template": draft.template_key,
            "version": version.number,
            "approved": final,
        },
    }


async def tender_of(session: AsyncSession, draft: TenderDraft) -> Tender | None:
    return await session.scalar(select(Tender).where(Tender.draft_id == draft.id))


async def tender_problem(
    session: AsyncSession, draft: TenderDraft, latest: TenderDraftVersion | None
) -> str | None:
    """Why the draft has no tender in the Tenders section yet, in words for the officer."""
    if latest is None or await tender_of(session, draft) is not None:
        return None
    if not all(c["ok"] for c in latest.checks):
        return "The documents failed their checks, so they are not added to Tenders yet."
    try:
        reference = tender_values(latest.values)["reference_no"]
    except NotReady as exc:
        return str(exc)
    if await session.scalar(
        select(Tender.id).where(func.lower(Tender.reference_no) == reference.lower())
    ):
        return f"A tender with the reference {reference} is already in Tenders."
    return None


def _filename(values: dict[str, Any], doc: str, fmt: str, number: int, final: bool) -> str:
    notice = str(values.get("notice_no") or "").strip()
    name = f"Notice{notice}_{doc}" if notice else doc
    return f"{name}_v{number}{'' if final else '_preview'}.{fmt}"


async def link_tender(
    session: AsyncSession,
    draft: TenderDraft,
    version: TenderDraftVersion,
    template: TenderTemplate,
    files: dict[str, bytes],
    keys: dict[str, str],
    actor: User,
    *,
    final: bool,
) -> list[uuid.UUID]:
    """Create or update the draft's tender and point its documents to this version's files.

    Previews (final=False) bring the DTP and notice; the BOQ can't carry a watermark, so it
    joins on approval (final=True), as for downloads. Returns the jobs to start after commit.
    Nothing happens (and the draft page says why) if a value is missing or the reference is
    already used by another tender."""
    try:
        values = tender_values(version.values)
    except NotReady:
        return []
    tender = await tender_of(session, draft)
    taken = await session.scalar(
        select(Tender).where(func.lower(Tender.reference_no) == str(values["reference_no"]).lower())
    )
    if tender is None:
        if taken is not None:
            return []  # someone added this tender by hand: no duplicate
        tender = Tender(
            id=uuid.uuid4(),
            department_id=draft.department_id,
            work_category=template.work_category,
            source=TenderSource.GENERATED,
            draft_id=draft.id,
            details=_details(None, version.values, draft, version, final),
            # Its region from the places the notice names (the officer can change it)
            region=guess_region(
                values.get("title"), *(str(v) for v in (version.values or {}).values())
            ),
            **values,
        )
        session.add(tender)
        await session.flush()
        record_audit(
            session, action="tender.created", entity_type="tender", entity_id=tender.id,
            actor=actor,
            after={"reference_no": tender.reference_no,
                   "estimated_cost": str(tender.estimated_cost), "source": "generated",
                   "draft_id": str(draft.id), "version": version.number},
        )  # fmt: skip
    else:
        await lock_tender(session, tender)
        if taken is not None and taken.id != tender.id:
            values["reference_no"] = tender.reference_no  # keep its own; the other is taken
        before = {k: str(getattr(tender, k)) for k in values}
        for name, value in values.items():
            setattr(tender, name, value)
        tender.details = _details(tender, version.values, draft, version, final)
        record_audit(
            session, action="tender.updated_from_draft", entity_type="tender",
            entity_id=tender.id, actor=actor, before=before,
            after={**{k: str(v) for k, v in values.items()}, "version": version.number,
                   "approved": final},
        )  # fmt: skip

    # The tender's generated documents now come from this version: the old rows go (their
    # files belong to the draft and stay), new rows point to this version's files.
    old = await session.scalars(
        select(Document).where(
            Document.tender_id == tender.id,
            Document.bid_id.is_(None),
            Document.part_of.is_(None),
            Document.storage_key.startswith(f"{DRAFT_FILES}{draft.id}/"),
        )
    )
    for document in old:
        await session.delete(document)
    await session.flush()

    jobs: list[uuid.UUID] = []
    for doc, data in files.items():
        fmt = template.documents[doc].format
        if doc not in DOC_TYPES or (not final and fmt != "pdf"):
            continue
        document = Document(
            id=uuid.uuid4(),
            tender_id=tender.id,
            doc_type=DOC_TYPES[doc],
            original_filename=_filename(version.values, doc, fmt, version.number, final),
            storage_key=keys[doc],
            content_type=CONTENT_TYPES[fmt],
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
        )
        session.add(document)
        jobs.append(new_job(session, "document.inspect", {"document_id": str(document.id)}).id)
        record_audit(
            session, action="document.uploaded", entity_type="document", entity_id=document.id,
            actor=actor,
            after={"filename": document.original_filename, "sha256": document.sha256,
                   "bid_id": None, "from_draft": str(draft.id), "version": version.number},
        )  # fmt: skip
    return jobs
