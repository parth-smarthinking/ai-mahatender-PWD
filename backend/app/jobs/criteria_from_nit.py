"""Job "tender.criteria_from_nit": the AI reads the NIT and the tender's criteria are set
from it (see app/ai/nit_criteria.py for how answers and template are combined).

Replaces the tender's existing criteria, like applying the template with replace=true, and
only while criteria may still change. Mismatches between the NIT and the tender record are
reported in the job result, never written over the record.
"""

import asyncio
import hashlib
import uuid
from typing import Any

from sqlalchemy import select

from app.ai.nit_criteria import plan_criteria, read_nit
from app.ai.pages import read_pages
from app.core.config import get_settings
from app.criteria.template import load_template
from app.jobs.context import JobContext
from app.models import Criterion, CriterionMethod, Document, Tender, TenderStatus, User
from app.services.audit import record_audit
from app.services.checklists import lock_tender
from app.services.criteria import tender_facts

EDITABLE = {TenderStatus.DRAFT, TenderStatus.PUBLISHED, TenderStatus.BID_CLOSED}
NIT_MAX_PAGES = 15  # NITs are longer than certificates


async def criteria_from_nit(ctx: JobContext) -> dict[str, Any]:
    if ctx.llm is None:
        raise RuntimeError("AI is disabled (AI_PROVIDER=disabled)")
    session = ctx.session
    payload = ctx.job.payload
    tender = await session.get(Tender, uuid.UUID(payload["tender_id"]))
    nit = await session.get(Document, uuid.UUID(payload["nit_document_id"]))
    if tender is None or nit is None or nit.tender_id != tender.id:
        raise LookupError("tender or NIT document no longer exists")
    if tender.status not in EDITABLE:  # it may have changed while the job waited
        raise RuntimeError(f"criteria can't change: the tender is {tender.status.value}")
    template = load_template(tender.work_category)
    if template is None:
        raise LookupError(f"no criteria template for {tender.work_category}")

    data = await asyncio.to_thread(ctx.storage.read, nit.storage_key)
    if hashlib.sha256(data).hexdigest() != nit.sha256:
        raise ValueError("stored NIT does not match the uploaded fingerprint")
    pages = await asyncio.to_thread(read_pages, data, nit.content_type, NIT_MAX_PAGES)
    if not pages:
        raise ValueError("the NIT has no readable pages")
    ctx.job.progress = 20
    await session.commit()

    answer, usage = await read_nit(ctx.llm, pages, template)
    facts = tender_facts(tender)
    plan = plan_criteria(
        answer,
        template,
        get_settings().ai_low_confidence,
        {
            "estimated_cost_inr": tender.estimated_cost,
            "emd_inr": tender.emd_amount,
            "completion_months": tender.completion_months,
            "bid_end": facts.bid_end.isoformat() if facts.bid_end else None,
        },
    )

    await lock_tender(session, tender)
    await session.refresh(tender)
    if tender.status not in EDITABLE:
        raise RuntimeError(f"criteria can't change: the tender is {tender.status.value}")
    existing = list(
        await session.scalars(
            select(Criterion).where(
                Criterion.tender_id == tender.id,
                Criterion.checklist_id.is_(None),
            )
        )
    )
    for old in existing:
        await session.delete(old)
    await session.flush()
    for order, p in enumerate(plan.criteria, start=1):
        session.add(
            Criterion(
                tender_id=tender.id,
                code=p.code,
                title=p.title,
                check=p.check,
                method=p.template.method if p.template else CriterionMethod.MANUAL,
                params=p.params,
                evidence_doc_types=p.template.evidence if p.template else [],
                rule_text=p.template.rule_text if p.template else p.rule_text,
                source="nit_ai",
                needs_verification=p.needs_verification,
                nit_evidence={**p.evidence, "document_id": str(nit.id)},
                sort_order=order,
            )
        )

    actor = (
        await session.get(User, uuid.UUID(payload["user_id"])) if payload.get("user_id") else None
    )
    record_audit(
        session,
        action="criteria.from_nit",
        entity_type="tender",
        entity_id=tender.id,
        actor=actor,
        before={"criteria": [c.code for c in existing]} if existing else None,
        after={
            "nit_document_id": str(nit.id),
            "criteria": [p.code for p in plan.criteria],
            "not_in_nit": plan.not_in_nit,
            "mismatches": plan.mismatches,
        },
    )
    return {
        "criteria": [p.code for p in plan.criteria],
        "needs_verification": [p.code for p in plan.criteria if p.needs_verification],
        "not_in_nit": plan.not_in_nit,
        "mismatches": plan.mismatches,
        "issues": plan.issues,
        **usage,
    }
