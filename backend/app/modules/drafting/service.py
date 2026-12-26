"""Creating a tender from a template: describe it, fill the gaps, generate, approve."""

import asyncio
import logging
import uuid
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.problems import BadGateway, Conflict, Invalid, NotFound, TooLarge, UnsupportedFile
from app.infrastructure.ai.llm import LLMClient, LLMError
from app.infrastructure.storage.s3 import Storage
from app.models import AuditLog, DraftStatus, TenderDraft, TenderDraftVersion, User, UserRole
from app.modules.drafting.documents.generate import PREVIEW_WATERMARK, generate
from app.modules.drafting.documents.pdf_fill import FillError
from app.modules.drafting.documents.template import (
    TenderTemplate,
    list_tender_templates,
    load_tender_template,
)
from app.modules.drafting.documents.values import check_values
from app.modules.drafting.documents.xls_fill import XlsFillError
from app.modules.drafting.drafts import (
    AfterCommit,
    apply_intake,
    approve_version,
    make_version,
    new_fields,
    plain_values,
    questions,
    set_fields,
)
from app.modules.drafting.intake import read_tender_details
from app.modules.drafting.schemas import (
    Approve,
    DraftCreate,
    DraftRead,
    DraftTender,
    FieldsUpdate,
    HistoryItem,
    ReadText,
    TemplateField,
    TemplateRead,
    TemplateStep,
    TranscriptRead,
    VersionRead,
    VersionSummary,
)
from app.modules.drafting.tender_link import tender_of, tender_problem
from app.modules.jobs.service import JobQueue
from app.services.access import can_access_department
from app.services.audit import record_audit

# Words that help speech-to-text spell tender terms correctly.
log = logging.getLogger(__name__)

TRANSCRIBE_HINT = (
    "Tender notice, estimate number, name of work, estimated cost, EMD, earnest money, "
    "security deposit, B-1, lakh, crore, South Mumbai Electrical Division, P.W.D."
)


@dataclass(frozen=True)
class StoredFile:
    """A document to send to the officer, read piece by piece."""

    name: str
    format: str  # a key of CONTENT_TYPES
    chunks: Iterator[bytes]


def _template(key: str) -> TenderTemplate:
    template = load_tender_template(key)
    if template is None:
        raise NotFound("Template not found")
    return template


async def _draft(session: AsyncSession, user: User, draft_id: uuid.UUID) -> TenderDraft:
    draft = await session.get(TenderDraft, draft_id)
    if draft is None or not can_access_department(user, draft.department_id):
        raise NotFound("Draft not found")
    return draft


async def _versions(session: AsyncSession, draft: TenderDraft) -> list[TenderDraftVersion]:
    rows = await session.scalars(
        select(TenderDraftVersion)
        .where(TenderDraftVersion.draft_id == draft.id)
        .order_by(TenderDraftVersion.number)
    )
    return list(rows)


async def _version(session: AsyncSession, draft: TenderDraft, number: int) -> TenderDraftVersion:
    version = await session.scalar(
        select(TenderDraftVersion).where(
            TenderDraftVersion.draft_id == draft.id, TenderDraftVersion.number == number
        )
    )
    if version is None:
        raise NotFound("Version not found")
    return version


async def _view(session: AsyncSession, draft: TenderDraft) -> DraftRead:
    template = _template(draft.template_key)
    errors, warnings = check_values(template, plain_values(draft))
    versions = await _versions(session, draft)
    approved = next((v.number for v in versions if v.id == draft.approved_version_id), None)
    tender = await tender_of(session, draft)
    return DraftRead(
        id=draft.id,
        template_key=draft.template_key,
        template_title=template.title,
        status=draft.status,
        revision=draft.revision,
        input_text=draft.input_text,
        fields=draft.fields or {},
        questions=questions(template, draft),
        errors=errors,
        warnings=warnings,
        conflicts=(draft.ai_notes or {}).get("conflicts", []),
        ready_to_generate=not errors and not (draft.ai_notes or {}).get("conflicts"),
        versions=[
            VersionSummary(
                number=v.number,
                created_at=v.created_at,
                draft_revision=v.draft_revision,
                checks_ok=all(c["ok"] for c in v.checks),
                approved_at=v.approved_at,
                current=v.draft_revision == draft.revision,
            )
            for v in versions
        ],
        approved_version=approved,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
        tender=DraftTender(id=tender.id, reference_no=tender.reference_no) if tender else None,
        tender_problem=await tender_problem(session, draft, versions[-1] if versions else None),
    )


async def _ai_read(
    session: AsyncSession, llm: LLMClient | None, draft: TenderDraft, text: str, user: User
) -> None:
    if llm is None:
        raise Conflict("AI is switched off; fill in the form")
    try:
        intake = await read_tender_details(llm, _template(draft.template_key), text)
    except LLMError as exc:
        raise BadGateway(f"AI could not read it: {exc}") from exc
    apply_intake(session, draft, intake, text, user)


async def _after_commit(storage: Storage, queue: JobQueue, after: AfterCommit) -> None:
    """Start the tender's document jobs (their rows are saved now) and delete old previews."""
    for job_id in after.jobs:
        queue.enqueue(job_id)
    for key in after.delete:
        try:
            await asyncio.to_thread(storage.delete, key)
        except Exception:  # only space is lost; nothing points to the file any more
            log.exception("could not delete old preview %s", key)


async def templates(_user: User) -> list[TemplateRead]:
    return [
        TemplateRead(
            key=t.key,
            title=t.title,
            division=t.division,
            version=t.version,
            documents={k: d.title for k, d in t.documents.items()},
            fields=[TemplateField(**f.__dict__) for f in t.fields],
            steps=[TemplateStep(**s.__dict__) for s in t.steps],
        )
        for t in list_tender_templates()
    ]


async def transcribe(
    session: AsyncSession, user: User, llm: LLMClient | None, audio: UploadFile
) -> TranscriptRead:
    """Turn a recording into text. The recording is not stored anywhere."""
    if llm is None:
        raise Conflict("AI is switched off; type the details")
    if not (audio.content_type or "").startswith(("audio/", "video/webm")):
        raise UnsupportedFile("Send an audio recording")
    limit = get_settings().ai_max_audio_mb * 1024 * 1024
    data = await audio.read(limit + 1)
    if len(data) > limit:
        raise TooLarge("Recording too long; record in shorter parts")
    if not data:
        raise Invalid("The recording is empty")
    try:
        result = await llm.transcribe(
            audio=data, filename=audio.filename or "speech.webm", prompt=TRANSCRIBE_HINT
        )
    except LLMError as exc:
        raise BadGateway(f"Could not transcribe: {exc}") from exc
    record_audit(
        session,
        action="tender_draft.transcribed",
        entity_type="tender_draft",
        actor=user,
        after={"bytes": len(data), "model": result.model},
    )
    await session.commit()
    return TranscriptRead(text=result.text)


async def create_draft(
    body: DraftCreate, session: AsyncSession, user: User, llm: LLMClient | None
) -> DraftRead:
    template = _template(body.template_key)
    department_id = user.department_id
    if user.role is UserRole.ADMIN and body.department_id:
        department_id = body.department_id
    if department_id is None:
        raise Invalid("department_id is required")
    draft = TenderDraft(
        id=uuid.uuid4(),
        department_id=department_id,
        created_by_id=user.id,
        template_key=template.key,
        fields=new_fields(template),
        ai_notes={},
        revision=1,
        status=DraftStatus.EDITING,
    )
    session.add(draft)
    record_audit(
        session,
        action="tender_draft.created",
        entity_type="tender_draft",
        entity_id=draft.id,
        actor=user,
        after={"template": template.key, "defaults": new_fields(template)},
    )
    if body.text and body.text.strip():
        await _ai_read(session, llm, draft, body.text.strip(), user)
    await session.commit()
    await session.refresh(draft)
    return await _view(session, draft)


async def list_drafts(session: AsyncSession, user: User) -> list[DraftRead]:
    query = select(TenderDraft).order_by(TenderDraft.updated_at.desc())
    if user.role is not UserRole.ADMIN:
        query = query.where(TenderDraft.department_id == user.department_id)
    return [await _view(session, d) for d in await session.scalars(query)]


async def get_draft(draft_id: uuid.UUID, session: AsyncSession, user: User) -> DraftRead:
    return await _view(session, await _draft(session, user, draft_id))


async def read_more(
    draft_id: uuid.UUID, body: ReadText, session: AsyncSession, user: User, llm: LLMClient | None
) -> DraftRead:
    """The AI reads (more, or corrected) text. Values the officer set themselves stay."""
    draft = await _draft(session, user, draft_id)
    await _ai_read(session, llm, draft, body.text.strip(), user)
    await session.commit()
    await session.refresh(draft)
    return await _view(session, draft)


async def update_fields(
    draft_id: uuid.UUID, body: FieldsUpdate, session: AsyncSession, user: User
) -> DraftRead:
    draft = await _draft(session, user, draft_id)
    if body.revision != draft.revision:
        raise Conflict("The draft changed since you loaded it; reload and retry")
    template = _template(draft.template_key)
    unknown = set(body.values) - {f.name for f in template.fields}
    if unknown:
        raise Invalid(f"Unknown fields: {unknown}")
    set_fields(session, draft, body.values, user)
    await session.commit()
    await session.refresh(draft)
    return await _view(session, draft)


async def generate_documents(
    draft_id: uuid.UUID, session: AsyncSession, user: User, storage: Storage, queue: JobQueue
) -> VersionRead:
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    errors, _ = check_values(template, plain_values(draft))
    conflicts = (draft.ai_notes or {}).get("conflicts")
    if errors or conflicts:
        raise Invalid(
            {"message": "Answer the open questions first", "errors": errors,
             "conflicts": conflicts},
        )  # fmt: skip
    try:
        version, after = await make_version(session, storage, draft, template, user)
    except (FillError, XlsFillError) as exc:
        raise Invalid({"field": exc.field, "message": str(exc)}) from exc
    await session.commit()
    await _after_commit(storage, queue, after)
    return _version_view(template, draft, version)


def _version_view(
    template: TenderTemplate, draft: TenderDraft, version: TenderDraftVersion
) -> VersionRead:
    labels = {f.name: f.label for f in template.fields}
    labels["work_title"] = "Estimate number and name of work"
    return VersionRead(
        number=version.number,
        created_at=version.created_at,
        draft_revision=version.draft_revision,
        current=version.draft_revision == draft.revision,
        values=version.values,
        inserted={
            doc: [{**i, "label": labels.get(i.get("field") or "", "")} for i in items]
            for doc, items in version.inserted.items()
        },
        checks=version.checks,
        previews=[d for d in version.preview_files if template.documents[d].format == "pdf"],
        approved_at=version.approved_at,
        downloads=sorted((version.final_files or {}).keys()),
    )


async def get_version(
    draft_id: uuid.UUID, number: int, session: AsyncSession, user: User
) -> VersionRead:
    draft = await _draft(session, user, draft_id)
    version = await _version(session, draft, number)
    return _version_view(_template(draft.template_key), draft, version)


async def preview(
    draft_id: uuid.UUID, number: int, doc: str, session: AsyncSession, user: User, storage: Storage
) -> StoredFile:
    """The watermarked preview PDF. The BOQ is shown cell by cell in the version instead."""
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    version = await _version(session, draft, number)
    if doc not in version.preview_files or template.documents[doc].format != "pdf":
        raise NotFound("No preview for this document")
    name = f"DRAFT_v{number}_{doc}.pdf"
    key = version.preview_files[doc]
    if await asyncio.to_thread(storage.exists, key):
        return StoredFile(name, "pdf", storage.iter_chunks(key))
    # Only the newest preview is kept: an older one is made again from its saved values.
    try:
        made = await asyncio.to_thread(generate, template, version.values, PREVIEW_WATERMARK)
    except (FillError, XlsFillError) as exc:
        raise Conflict(str(exc)) from exc
    return StoredFile(name, "pdf", iter([made.files[doc]]))


async def approve(
    draft_id: uuid.UUID,
    number: int,
    body: Approve,
    session: AsyncSession,
    user: User,
    storage: Storage,
    queue: JobQueue,
) -> VersionRead:
    if not body.confirm:
        raise Invalid("Confirm the review first")
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    version = await _version(session, draft, number)
    if version.draft_revision != draft.revision:
        raise Conflict(
            "These documents are older than the current values; generate them again first",
        )
    if version.approved_at is not None:
        raise Conflict("This version is already approved")
    if not all(c["ok"] for c in version.checks):
        raise Conflict("This version failed its checks")
    try:
        after = await approve_version(session, storage, draft, version, template, user)
    except (ValueError, FillError, XlsFillError) as exc:
        raise Conflict(str(exc)) from exc
    await session.commit()
    await _after_commit(storage, queue, after)
    return _version_view(template, draft, version)


async def download(
    draft_id: uuid.UUID, number: int, doc: str, session: AsyncSession, user: User, storage: Storage
) -> StoredFile:
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    version = await _version(session, draft, number)
    if version.final_files is None:
        raise Conflict("Approve this version before downloading")
    if doc not in version.final_files:
        raise NotFound("No such document")
    fmt = template.documents[doc].format
    notice = str(version.values.get("notice_no") or "")
    record_audit(
        session, action="tender_draft.downloaded", entity_type="tender_draft",
        entity_id=draft.id, actor=user, after={"version": number, "document": doc},
    )  # fmt: skip
    await session.commit()
    chunks = storage.iter_chunks(version.final_files[doc])
    return StoredFile(f"Notice{notice}_{doc}.{fmt}", fmt, chunks)


async def history(draft_id: uuid.UUID, session: AsyncSession, user: User) -> list[HistoryItem]:
    draft = await _draft(session, user, draft_id)
    rows = await session.execute(
        select(AuditLog, User.email, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.entity_type == "tender_draft", AuditLog.entity_id == draft.id)
        .order_by(AuditLog.created_at)
    )
    return [
        HistoryItem(
            at=a.created_at,
            by=email,
            by_name=name,
            action=a.action,
            before=a.before,
            after=a.after,
        )
        for a, email, name in rows
    ]
