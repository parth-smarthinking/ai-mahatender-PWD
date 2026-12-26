"""Preparing, editing and confirming a tender's checklist."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Invalid, NotFound
from app.criteria.checks import CHECKS, validate_params
from app.criteria.doc_types import load_document_types
from app.criteria.template import available_templates, load_template
from app.infrastructure.ai.llm import LLMClient
from app.infrastructure.storage.s3 import Storage
from app.models import (
    Criterion,
    CriterionMethod,
    Document,
    JobStatus,
    Tender,
    TenderStatus,
    User,
)
from app.modules.checklists import ahead as checklist_ahead
from app.modules.checklists import paper_values, requirements
from app.modules.checklists.schemas import (
    ChecklistRead,
    ConfirmChecklist,
    CriterionCreate,
    CriterionRead,
    CriterionUpdate,
    NitReadStarted,
    PickSuggestions,
    RequirementsRead,
    Suggestion,
    TemplateInfo,
)
from app.modules.checklists.starter import (
    combined,
    is_complete,
    notice_from_reading,
    read_notice,
    starter_criteria,
    without_amounts,
)
from app.modules.checklists.versions import (
    active_checklist,
    confirm_version,
    draft_criteria,
    snapshot,
    source_documents,
    source_manifest,
    suggest_clauses,
)
from app.modules.documents.fact_schemas import TECHNICAL_TYPES
from app.modules.documents.upload import is_pending
from app.modules.jobs.service import JobQueue, is_running, new_job
from app.modules.tenders.facts import tender_facts
from app.modules.tenders.locking import lock_tender
from app.services.access import get_tender_for
from app.services.audit import record_audit

EDITABLE = {TenderStatus.DRAFT, TenderStatus.PUBLISHED, TenderStatus.BID_CLOSED}


def to_read(criterion: Criterion, tender: Tender) -> CriterionRead:
    check = CHECKS.get(criterion.check) if criterion.check else None
    values: dict[str, Any] = {}
    warnings: list[str] = []
    if check is not None:
        thresholds = check.thresholds(criterion.params, tender_facts(tender))
        values, warnings = thresholds.values, thresholds.warnings
    return CriterionRead(
        id=criterion.id,
        code=criterion.code,
        title=criterion.title,
        check=criterion.check,
        method=criterion.method,
        params=criterion.params,
        evidence_doc_types=criterion.evidence_doc_types,
        rule_text=criterion.rule_text,
        source=criterion.source,
        needs_verification=criterion.needs_verification,
        nit_evidence=criterion.nit_evidence,
        clause=criterion.clause,
        mandatory=criterion.mandatory,
        sort_order=criterion.sort_order,
        thresholds=values,
        warnings=warnings,
    )


def _ensure_editable(tender: Tender) -> None:
    if tender.status not in EDITABLE:
        raise Conflict(
            f"Criteria can't change once the tender is '{tender.status.value}'",
        )


def _check_evidence(types: list[str]) -> None:
    if unknown := set(types) - (set(load_document_types()) | TECHNICAL_TYPES):
        raise Invalid(f"Unknown document types: {sorted(unknown)}")


async def _get_criterion(
    session: AsyncSession, tender: Tender, criterion_id: uuid.UUID
) -> Criterion:
    criterion = await session.get(Criterion, criterion_id)
    if criterion is None or criterion.tender_id != tender.id or criterion.checklist_id is not None:
        raise NotFound("Criterion not found")
    return criterion


async def get_checklist(
    tender_id: uuid.UUID, session: AsyncSession, user: User
) -> ChecklistRead | None:
    tender = await get_tender_for(session, user, tender_id)
    checklist = await active_checklist(session, tender.id)
    if checklist is None:
        return None
    return ChecklistRead(
        id=checklist.id,
        version=checklist.version,
        sources=checklist.sources,
        sources_current=checklist.sources
        == source_manifest(await source_documents(session, tender.id)),
    )


async def prepare_checklist(
    tender_id: uuid.UUID, session: AsyncSession, user: User, storage: Storage, llm: LLMClient | None
) -> list[CriterionRead]:
    """The draft checklist. Made on first use from the tender notice (if the AI is on), the
    tender record and the department's template. The clear requirements the AI found are
    ticked by the system; the officer fills the gaps."""
    tender = await get_tender_for(session, user, tender_id)
    _ensure_editable(tender)
    draft = await draft_criteria(session, tender)
    if not draft:
        # Reading files and asking the AI takes seconds: done before taking the tender lock,
        # and usually already done by the worker while the bidder's files were processed.
        documents = await source_documents(session, tender.id)
        ahead = await checklist_ahead.result(session, tender)
        suggestions = ahead.clauses if ahead else await suggest_clauses(storage, documents)
        # The tender papers already read in full (and unchanged): no second reading, unless
        # that reading missed a value every notice states; then the notice fills the gaps.
        reading = await requirements.current_reading(session, tender)
        notice = notice_from_reading(reading) if reading else None
        if not is_complete(notice):
            read = ahead.notice if ahead else None
            notice = combined(notice, read or await read_notice(llm, storage, documents))
        if reading:
            notice = without_amounts(notice, requirements.contested(reading))
        await lock_tender(session, tender)
        _ensure_editable(tender)
        draft = await draft_criteria(session, tender)  # someone else may have made it meanwhile
        if not draft:
            draft = starter_criteria(tender, suggestions, notice, reading)
            session.add_all(draft)
            await session.commit()
    if await requirements.tick_clear(session, tender):
        draft = await draft_criteria(session, tender)
    await lock_tender(session, tender)
    await paper_values.fill_from_papers(session, storage, tender, draft, user)
    await session.commit()  # also lets go of the tender lock
    return [to_read(c, tender) for c in draft]


async def confirm_checklist(
    tender_id: uuid.UUID, session: AsyncSession, user: User, body: ConfirmChecklist | None = None
) -> ChecklistRead:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    _ensure_editable(tender)
    closing = body.bid_submission_end if body else None
    checklist = await confirm_version(session, tender, user, closing)
    await session.commit()
    return ChecklistRead(id=checklist.id, version=checklist.version, sources=checklist.sources)


async def _requirements(session: AsyncSession, tender: Tender, ai_on: bool) -> RequirementsRead:
    job = await requirements.latest_job(session, tender)
    has_files = bool(await source_documents(session, tender.id))
    papers = paper_values.shown(tender)
    if job is None:
        return RequirementsRead(ai_on=ai_on, has_files=has_files, papers=papers)
    result = (job.result or {}) if job.status is JobStatus.SUCCEEDED else {}
    draft = await draft_criteria(session, tender)
    return RequirementsRead(
        ai_on=ai_on,
        has_files=has_files,
        job_id=job.id,
        status=job.status.value,
        running=is_running(job),
        progress=job.progress,
        error=job.error,
        current=await requirements.is_current(session, tender, job),
        ticked="auto_added" in result,
        suggestions=[
            Suggestion(
                **s,
                added=(added := requirements.is_added(job, s, draft)),
                unclear=not added and requirements.is_unclear(s, result, draft),
            )
            for s in result.get("suggestions", [])
        ],
        set_aside=result.get("set_aside", []),
        conflicts=result.get("conflicts", []),
        not_required=result.get("not_required", []),
        unread=result.get("unread", []),
        documents=result.get("documents", []),
        boq=result.get("boq", []),
        papers=papers,
    )


async def get_requirements(
    tender_id: uuid.UUID, session: AsyncSession, user: User, llm: LLMClient | None, storage: Storage
) -> RequirementsRead:
    tender = await get_tender_for(session, user, tender_id)
    await paper_values.remember_papers(session, storage, tender)
    return await _requirements(session, tender, llm is not None)


async def start_reading(
    tender_id: uuid.UUID, session: AsyncSession, user: User, llm: LLMClient | None, queue: JobQueue
) -> RequirementsRead:
    """The AI reads every page of the tender's DTP, notice and corrigenda, in the background."""
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)  # two clicks must not start (and pay for) two readings
    _ensure_editable(tender)
    if llm is None:
        raise Conflict("AI is disabled")
    documents = await source_documents(session, tender.id)
    if not documents:
        raise Conflict("Upload the tender's DTP or notice first")
    if any(is_pending(document) for document in documents):
        raise Conflict("Wait until the tender files are checked")
    if not is_running(await requirements.latest_job(session, tender)):
        files = requirements.fingerprint(documents)
        job = new_job(session, requirements.KIND, {"tender_id": str(tender.id), "files": files})
        record_audit(
            session,
            action="requirements.read_requested",
            entity_type="tender",
            entity_id=tender.id,
            actor=user,
            after={"files": [document.original_filename for document in documents]},
        )
        await session.commit()
        queue.enqueue(job.id)
    return await _requirements(session, tender, True)


async def add_requirements(
    tender_id: uuid.UUID, body: PickSuggestions, session: AsyncSession, user: User, storage: Storage
) -> list[CriterionRead]:
    """Put the suggestions the officer ticked on the draft checklist."""
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    _ensure_editable(tender)
    job = await requirements.latest_job(session, tender)
    if job is None or job.id != body.job_id or job.status is not JobStatus.SUCCEEDED:
        raise Conflict("The suggestions changed. Check them again.")
    if not await requirements.is_current(session, tender, job):
        raise Conflict("The tender files changed. Read them again.")
    offered = {s["key"]: s for s in (job.result or {}).get("suggestions", [])}
    if unknown := set(body.keys) - offered.keys():
        raise Invalid(f"Unknown suggestions: {sorted(unknown)}")
    draft = await draft_criteria(session, tender)
    if not draft:  # the standard checks come first, as when the checklist is opened
        draft = starter_criteria(tender, {}, None)
        session.add_all(draft)
        await session.flush()
    done = requirements.added_ids(draft)
    for key, suggestion in offered.items():
        if key not in body.keys or requirements.suggestion_id(job, suggestion) in done:
            continue
        requirements.add_to_draft(session, tender, draft, job, suggestion, user)
    # What the officer left out now is not ticked by the system later.
    job.result = {"auto_added": [], **(job.result or {})}
    await session.flush()
    draft = await draft_criteria(session, tender)
    await paper_values.fill_from_papers(session, storage, tender, draft, user)
    await session.commit()
    return [to_read(c, tender) for c in await draft_criteria(session, tender)]


async def list_templates(_user: User) -> list[TemplateInfo]:
    result = []
    for work_category in available_templates():
        template = load_template(work_category)
        if template is not None:
            result.append(
                TemplateInfo(
                    work_category=work_category,
                    version=str(template.version),
                    criteria=[f"{c.code} {c.title}" for c in template.criteria],
                )
            )
    return result


async def apply_template(
    tender_id: uuid.UUID, session: AsyncSession, user: User, replace: bool = False
) -> list[CriterionRead]:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    _ensure_editable(tender)
    template = load_template(tender.work_category)
    if template is None:
        raise NotFound(f"No criteria template for '{tender.work_category}'")

    existing = await draft_criteria(session, tender)
    if existing and not replace:
        raise Conflict("Tender already has criteria; pass replace=true to redo")
    for old in existing:
        await session.delete(old)
    await session.flush()

    created = []
    for order, item in enumerate(template.criteria, start=1):
        criterion = Criterion(
            tender_id=tender.id,
            code=item.code,
            title=item.title,
            check=item.check,
            method=item.method,
            params=template.params_for(item),
            evidence_doc_types=item.evidence,
            rule_text=item.rule_text,
            source="template",
            needs_verification=item.verify,
            sort_order=order,
        )
        session.add(criterion)
        created.append(criterion)
    await session.flush()
    record_audit(
        session,
        action="criteria.template_applied",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        before={"criteria": [c.code for c in existing]} if existing else None,
        after={
            "template": tender.work_category,
            "version": str(template.version),
            "criteria": [c.code for c in created],
        },
    )
    await session.commit()
    return [to_read(c, tender) for c in created]


async def criteria_from_nit(
    tender_id: uuid.UUID,
    session: AsyncSession,
    user: User,
    queue: JobQueue,
    llm: LLMClient | None,
    document_id: uuid.UUID | None = None,
) -> NitReadStarted:
    """Start a background job: the AI reads the tender's NIT and sets the criteria from it
    (replacing any existing ones). 202 = accepted, follow the job."""
    tender = await get_tender_for(session, user, tender_id)
    _ensure_editable(tender)
    if llm is None:  # the same AI the rest of the API uses (and tests can replace)
        raise Conflict("AI is disabled; use the template instead")
    query = select(Document).where(Document.tender_id == tender.id, Document.bid_id.is_(None))
    if document_id:
        query = query.where(Document.id == document_id)
    else:
        query = query.where(Document.doc_type == "nit").order_by(Document.created_at.desc())
    nit = await session.scalar(query.limit(1))
    if nit is None:
        raise NotFound("Upload the NIT (doc_type 'nit') first")

    job = new_job(
        session,
        "tender.criteria_from_nit",
        {"tender_id": str(tender.id), "nit_document_id": str(nit.id), "user_id": str(user.id)},
    )
    record_audit(
        session,
        action="criteria.from_nit_requested",
        entity_type="tender",
        entity_id=tender.id,
        actor=user,
        after={"nit_document_id": str(nit.id)},
    )
    await session.commit()
    queue.enqueue(job.id)
    return NitReadStarted(job_id=job.id, nit_document_id=nit.id)


async def list_criteria(
    tender_id: uuid.UUID, session: AsyncSession, user: User
) -> list[CriterionRead]:
    tender = await get_tender_for(session, user, tender_id)
    return [to_read(c, tender) for c in await draft_criteria(session, tender)]


async def add_criterion(
    tender_id: uuid.UUID, body: CriterionCreate, session: AsyncSession, user: User
) -> CriterionRead:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    _ensure_editable(tender)
    if problems := validate_params(body.check, body.params):
        raise Invalid("; ".join(problems))
    _check_evidence(body.evidence_doc_types)
    taken = await session.scalar(
        select(Criterion.id).where(
            Criterion.tender_id == tender.id,
            Criterion.code == body.code,
            Criterion.checklist_id.is_(None),
        )
    )
    if taken:
        raise Conflict(f"Criterion {body.code} already exists")

    last = await session.scalar(
        select(func.max(Criterion.sort_order)).where(Criterion.tender_id == tender.id)
    )
    method = body.method or (CriterionMethod.RULE if body.check else CriterionMethod.MANUAL)
    criterion = Criterion(
        tender_id=tender.id,
        code=body.code,
        title=body.title,
        check=body.check,
        method=method,
        params=body.params,
        evidence_doc_types=body.evidence_doc_types,
        rule_text=body.rule_text,
        clause=body.clause.model_dump(mode="json") if body.clause else None,
        mandatory=body.mandatory,
        source="manual",
        sort_order=(last or 0) + 1,
    )
    session.add(criterion)
    await session.flush()
    record_audit(
        session,
        action="criterion.created",
        entity_type="criterion",
        entity_id=criterion.id,
        actor=user,
        after=snapshot(criterion),
    )
    await session.commit()
    return to_read(criterion, tender)


async def update_criterion(
    tender_id: uuid.UUID,
    criterion_id: uuid.UUID,
    body: CriterionUpdate,
    session: AsyncSession,
    user: User,
) -> CriterionRead:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    _ensure_editable(tender)
    criterion = await _get_criterion(session, tender, criterion_id)
    changes = body.model_dump(exclude_unset=True, mode="json")
    for key in ("title", "mandatory", "evidence_doc_types"):
        if key in changes and changes[key] is None:
            raise Invalid(f"{key} is required")

    if "params" in changes:
        # Merge: send only what changes, e.g. {"percent_of_estimated_cost": 40}
        merged = {**criterion.params, **(changes.pop("params") or {})}
        if problems := validate_params(criterion.check, merged):
            raise Invalid("; ".join(problems))
        changes["params"] = merged
        if criterion.nit_evidence and criterion.nit_evidence.get("from_template"):
            # The officer's own value is no longer the department's standard one
            left = [
                name
                for name in criterion.nit_evidence["from_template"]
                if merged.get(name) == criterion.params.get(name)
            ]
            criterion.nit_evidence = {**criterion.nit_evidence, "from_template": left}
    if "evidence_doc_types" in changes:
        _check_evidence(changes["evidence_doc_types"] or [])

    before = snapshot(criterion)
    for key, value in changes.items():
        setattr(criterion, key, value)
    after = snapshot(criterion)
    if after != before:
        record_audit(
            session,
            action="criterion.updated",
            entity_type="criterion",
            entity_id=criterion.id,
            actor=user,
            before=before,
            after=after,
        )
    await session.commit()
    return to_read(criterion, tender)


async def delete_criterion(
    tender_id: uuid.UUID, criterion_id: uuid.UUID, session: AsyncSession, user: User
) -> None:
    tender = await get_tender_for(session, user, tender_id)
    await lock_tender(session, tender)
    _ensure_editable(tender)
    criterion = await _get_criterion(session, tender, criterion_id)
    record_audit(
        session,
        action="criterion.deleted",
        entity_type="criterion",
        entity_id=criterion.id,
        actor=user,
        before=snapshot(criterion),
    )
    await session.delete(criterion)
    await session.commit()
