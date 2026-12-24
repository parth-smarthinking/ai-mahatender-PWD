"""Create tender with AI: describe the tender, answer what's missing, review, approve.

GET    /api/v1/tender-drafts/templates                         formats officers can use
POST   /api/v1/tender-drafts/transcribe                        speech -> editable text
POST   /api/v1/tender-drafts                                   start (optionally with text)
GET    /api/v1/tender-drafts                                   my department's drafts
GET    /api/v1/tender-drafts/{id}                              values, questions, versions
POST   /api/v1/tender-drafts/{id}/read                         AI reads more / corrected text
PATCH  /api/v1/tender-drafts/{id}/fields                       officer sets or corrects values
POST   /api/v1/tender-drafts/{id}/generate                     make DTP + notice + BOQ; the
                                                               draft's tender appears in Tenders
GET    /api/v1/tender-drafts/{id}/versions/{n}                 what was inserted where, checks
GET    /api/v1/tender-drafts/{id}/versions/{n}/preview/{doc}   watermarked PDF (dtp, notice)
POST   /api/v1/tender-drafts/{id}/versions/{n}/approve         officer approves this version
GET    /api/v1/tender-drafts/{id}/versions/{n}/download/{doc}  final file, approved only
GET    /api/v1/tender-drafts/{id}/history                      every change, who and when

For tender officers and admins, within their own department.
"""

import asyncio
import io
import logging
import uuid
from datetime import datetime
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMClient, LLMError, get_llm
from app.ai.tender_intake import read_tender_details
from app.api.deps import require_roles
from app.core.config import get_settings
from app.core.db import SessionDep
from app.models import AuditLog, DraftStatus, TenderDraft, TenderDraftVersion, User, UserRole
from app.services.access import can_access_department
from app.services.audit import record_audit
from app.services.draft_tender import tender_of, tender_problem
from app.services.jobs import JobQueue, get_job_queue
from app.services.storage import Storage, get_storage
from app.services.tender_drafts import (
    AfterCommit,
    apply_intake,
    approve_version,
    make_version,
    new_fields,
    plain_values,
    questions,
    set_fields,
)
from app.tender_docs.generate import CONTENT_TYPES, PREVIEW_WATERMARK, generate
from app.tender_docs.pdf_fill import FillError
from app.tender_docs.template import (
    TenderTemplate,
    list_tender_templates,
    load_tender_template,
)
from app.tender_docs.values import check_values
from app.tender_docs.xls_fill import XlsFillError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/tender-drafts", tags=["create tender with AI"])

Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
LLMDep = Annotated[LLMClient | None, Depends(get_llm)]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]
# Words that help speech-to-text spell tender terms correctly.
TRANSCRIBE_HINT = (
    "Tender notice, estimate number, name of work, estimated cost, EMD, earnest money, "
    "security deposit, B-1, lakh, crore, South Mumbai Electrical Division, P.W.D."
)


# --- shapes ---------------------------------------------------------------------------------


class TemplateField(BaseModel):
    name: str
    label: str
    type: str
    required: bool
    default: str | None
    example: str | None
    help: str | None
    max_length: int | None
    pattern: str | None
    columns: list[dict[str, Any]] | None  # type "items": each row's columns


class TemplateStep(BaseModel):
    key: str
    title: str
    help: str | None
    fields: list[str]  # field names, in order


class TemplateRead(BaseModel):
    key: str
    title: str
    division: str
    version: int
    documents: dict[str, str]  # key -> title
    fields: list[TemplateField]
    steps: list[TemplateStep]  # the form, a few fields per screen; covers every field once


class DraftCreate(BaseModel):
    template_key: str
    text: str | None = Field(default=None, max_length=20000)
    department_id: uuid.UUID | None = None  # admins only; officers use their own


class ReadText(BaseModel):
    text: str = Field(min_length=3, max_length=20000)


class FieldsUpdate(BaseModel):
    # text for most fields; a list of rows for an "items" field (see tender_docs/items.py)
    values: dict[str, str | list[dict[str, Any]] | None]
    revision: int  # the draft revision you edited; a newer one means someone else changed it


class Approve(BaseModel):
    confirm: bool  # "I have reviewed the three documents and approve them"


class VersionSummary(BaseModel):
    number: int
    created_at: datetime
    draft_revision: int
    checks_ok: bool
    approved_at: datetime | None
    current: bool  # made from the draft's current values


class DraftTender(BaseModel):
    """The tender this draft made in the Tenders section."""

    id: uuid.UUID
    reference_no: str


class DraftRead(BaseModel):
    id: uuid.UUID
    template_key: str
    template_title: str
    status: DraftStatus
    revision: int
    input_text: str | None
    fields: dict[str, Any]  # {name: {value, source, quote?, confidence?}}
    questions: list[dict[str, str]]
    errors: dict[str, str]
    warnings: list[dict[str, str]]
    conflicts: list[dict[str, Any]]
    ready_to_generate: bool
    versions: list[VersionSummary]
    approved_version: int | None
    created_at: datetime
    updated_at: datetime
    tender: DraftTender | None = None  # in the Tenders section (made on the first Generate)
    tender_problem: str | None = None  # why it is not in Tenders yet


class VersionRead(BaseModel):
    number: int
    created_at: datetime
    draft_revision: int
    current: bool
    values: dict[str, Any]
    # per document: [{field, label, page | cell, text}]
    inserted: dict[str, list[dict[str, Any]]]
    checks: list[dict[str, Any]]
    previews: list[str]  # documents with a watermarked preview (dtp, notice)
    approved_at: datetime | None
    downloads: list[str]  # documents with a final file (after approval)


class HistoryItem(BaseModel):
    at: datetime
    by: str | None
    action: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None


# --- helpers --------------------------------------------------------------------------------


def _template(key: str) -> TenderTemplate:
    template = load_tender_template(key)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    return template


async def _draft(session: AsyncSession, user: User, draft_id: uuid.UUID) -> TenderDraft:
    draft = await session.get(TenderDraft, draft_id)
    if draft is None or not can_access_department(user, draft.department_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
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
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Version not found")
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
        raise HTTPException(status.HTTP_409_CONFLICT, "AI is switched off; fill in the form")
    try:
        intake = await read_tender_details(llm, _template(draft.template_key), text)
    except LLMError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"AI could not read it: {exc}") from exc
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


def _stream(storage: Storage, key: str, doc: str, fmt: str, name: str) -> StreamingResponse:
    return StreamingResponse(
        storage.iter_chunks(key),
        media_type=CONTENT_TYPES[fmt],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


# --- templates and speech -------------------------------------------------------------------


@router.get("/templates", response_model=list[TemplateRead])
async def templates(_user: Officer) -> list[TemplateRead]:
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


class TranscriptRead(BaseModel):
    text: str  # editable: the officer corrects it before the AI reads it


@router.post("/transcribe", response_model=TranscriptRead)
async def transcribe(
    session: SessionDep, user: Officer, llm: LLMDep, audio: Annotated[UploadFile, File()]
) -> TranscriptRead:
    """Turn a recording into text. The recording is not stored anywhere."""
    if llm is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "AI is switched off; type the details")
    if not (audio.content_type or "").startswith(("audio/", "video/webm")):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Send an audio recording")
    limit = get_settings().ai_max_audio_mb * 1024 * 1024
    data = await audio.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, "Recording too long; record in shorter parts"
        )
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The recording is empty")
    try:
        result = await llm.transcribe(
            audio=data, filename=audio.filename or "speech.webm", prompt=TRANSCRIBE_HINT
        )
    except LLMError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Could not transcribe: {exc}") from exc
    record_audit(
        session,
        action="tender_draft.transcribed",
        entity_type="tender_draft",
        actor=user,
        after={"bytes": len(data), "model": result.model},
    )
    await session.commit()
    return TranscriptRead(text=result.text)


# --- drafts ---------------------------------------------------------------------------------


@router.post("", response_model=DraftRead, status_code=status.HTTP_201_CREATED)
async def create_draft(
    body: DraftCreate, session: SessionDep, user: Officer, llm: LLMDep
) -> DraftRead:
    template = _template(body.template_key)
    department_id = user.department_id
    if user.role is UserRole.ADMIN and body.department_id:
        department_id = body.department_id
    if department_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "department_id is required")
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


@router.get("", response_model=list[DraftRead])
async def list_drafts(session: SessionDep, user: Officer) -> list[DraftRead]:
    query = select(TenderDraft).order_by(TenderDraft.updated_at.desc())
    if user.role is not UserRole.ADMIN:
        query = query.where(TenderDraft.department_id == user.department_id)
    return [await _view(session, d) for d in await session.scalars(query)]


@router.get("/{draft_id}", response_model=DraftRead)
async def get_draft(draft_id: uuid.UUID, session: SessionDep, user: Officer) -> DraftRead:
    return await _view(session, await _draft(session, user, draft_id))


@router.post("/{draft_id}/read", response_model=DraftRead)
async def read_more(
    draft_id: uuid.UUID, body: ReadText, session: SessionDep, user: Officer, llm: LLMDep
) -> DraftRead:
    """The AI reads (more, or corrected) text. Values the officer set themselves stay."""
    draft = await _draft(session, user, draft_id)
    await _ai_read(session, llm, draft, body.text.strip(), user)
    await session.commit()
    await session.refresh(draft)
    return await _view(session, draft)


@router.patch("/{draft_id}/fields", response_model=DraftRead)
async def update_fields(
    draft_id: uuid.UUID, body: FieldsUpdate, session: SessionDep, user: Officer
) -> DraftRead:
    draft = await _draft(session, user, draft_id)
    if body.revision != draft.revision:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The draft changed since you loaded it; reload and retry"
        )
    template = _template(draft.template_key)
    unknown = set(body.values) - {f.name for f in template.fields}
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown fields: {unknown}")
    set_fields(session, draft, body.values, user)
    await session.commit()
    await session.refresh(draft)
    return await _view(session, draft)


@router.post(
    "/{draft_id}/generate", response_model=VersionRead, status_code=status.HTTP_201_CREATED
)
async def generate_documents(
    draft_id: uuid.UUID, session: SessionDep, user: Officer, storage: StorageDep,
    queue: QueueDep,
) -> VersionRead:  # fmt: skip
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    errors, _ = check_values(template, plain_values(draft))
    conflicts = (draft.ai_notes or {}).get("conflicts")
    if errors or conflicts:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Answer the open questions first", "errors": errors,
             "conflicts": conflicts},
        )  # fmt: skip
    try:
        version, after = await make_version(session, storage, draft, template, user)
    except (FillError, XlsFillError) as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"field": exc.field, "message": str(exc)}
        ) from exc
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


@router.get("/{draft_id}/versions/{number}", response_model=VersionRead)
async def get_version(
    draft_id: uuid.UUID, number: int, session: SessionDep, user: Officer
) -> VersionRead:
    draft = await _draft(session, user, draft_id)
    version = await _version(session, draft, number)
    return _version_view(_template(draft.template_key), draft, version)


@router.get("/{draft_id}/versions/{number}/preview/{doc}")
async def preview(
    draft_id: uuid.UUID, number: int, doc: str, session: SessionDep, user: Officer,
    storage: StorageDep,
) -> StreamingResponse:  # fmt: skip
    """The watermarked preview PDF. The BOQ is shown cell by cell in the version instead."""
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    version = await _version(session, draft, number)
    if doc not in version.preview_files or template.documents[doc].format != "pdf":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No preview for this document")
    name = f"DRAFT_v{number}_{doc}.pdf"
    key = version.preview_files[doc]
    if await asyncio.to_thread(storage.exists, key):
        return _stream(storage, key, doc, "pdf", name)
    # Only the newest preview is kept: an older one is made again from its saved values.
    try:
        made = await asyncio.to_thread(generate, template, version.values, PREVIEW_WATERMARK)
    except (FillError, XlsFillError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return StreamingResponse(
        io.BytesIO(made.files[doc]),
        media_type=CONTENT_TYPES["pdf"],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


@router.post("/{draft_id}/versions/{number}/approve", response_model=VersionRead)
async def approve(
    draft_id: uuid.UUID, number: int, body: Approve, session: SessionDep, user: Officer,
    storage: StorageDep, queue: QueueDep,
) -> VersionRead:  # fmt: skip
    if not body.confirm:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Confirm the review first")
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    version = await _version(session, draft, number)
    if version.draft_revision != draft.revision:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "These documents are older than the current values; generate them again first",
        )
    if version.approved_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This version is already approved")
    if not all(c["ok"] for c in version.checks):
        raise HTTPException(status.HTTP_409_CONFLICT, "This version failed its checks")
    try:
        after = await approve_version(session, storage, draft, version, template, user)
    except (ValueError, FillError, XlsFillError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    await session.commit()
    await _after_commit(storage, queue, after)
    return _version_view(template, draft, version)


@router.get("/{draft_id}/versions/{number}/download/{doc}")
async def download(
    draft_id: uuid.UUID, number: int, doc: str, session: SessionDep, user: Officer,
    storage: StorageDep,
) -> StreamingResponse:  # fmt: skip
    draft = await _draft(session, user, draft_id)
    template = _template(draft.template_key)
    version = await _version(session, draft, number)
    if version.final_files is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Approve this version before downloading")
    if doc not in version.final_files:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such document")
    fmt = template.documents[doc].format
    notice = str(version.values.get("notice_no") or "")
    record_audit(
        session, action="tender_draft.downloaded", entity_type="tender_draft",
        entity_id=draft.id, actor=user, after={"version": number, "document": doc},
    )  # fmt: skip
    await session.commit()
    return _stream(storage, version.final_files[doc], doc, fmt, f"Notice{notice}_{doc}.{fmt}")


@router.get("/{draft_id}/history", response_model=list[HistoryItem])
async def history(draft_id: uuid.UUID, session: SessionDep, user: Officer) -> list[HistoryItem]:
    draft = await _draft(session, user, draft_id)
    rows = await session.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.entity_type == "tender_draft", AuditLog.entity_id == draft.id)
        .order_by(AuditLog.created_at)
    )
    return [
        HistoryItem(at=a.created_at, by=email, action=a.action, before=a.before, after=a.after)
        for a, email in rows
    ]
