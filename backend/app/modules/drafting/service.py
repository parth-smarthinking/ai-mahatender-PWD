"""Creating a tender from a template: describe it, fill the gaps, generate, approve."""

import asyncio
import logging
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.problems import BadGateway, Conflict, Invalid, NotFound, TooLarge, UnsupportedFile
from app.infrastructure.ai.llm import LLMClient, LLMError
from app.infrastructure.office.editor import is_configured
from app.infrastructure.storage.s3 import Storage
from app.models import (
    AuditLog,
    Department,
    DraftStatus,
    TenderDraft,
    TenderDraftVersion,
    User,
    UserRole,
)
from app.modules.drafting import editing
from app.modules.drafting.documents.assemble import clauses_for
from app.modules.drafting.documents.division import (
    WorkType,
    list_divisions,
    list_formats,
    list_work_types,
    load_division,
)
from app.modules.drafting.documents.edited import watermarked
from app.modules.drafting.documents.generate import PREVIEW_WATERMARK, check_docx, produce
from app.modules.drafting.documents.items import figure, parse_items, total
from app.modules.drafting.documents.items_excel import ItemsFileError, read_items
from app.modules.drafting.documents.pdf_export import to_pdf
from app.modules.drafting.documents.pdf_fill import FillError
from app.modules.drafting.documents.rules import calculate
from app.modules.drafting.documents.template import (
    TenderTemplate,
    compose,
    list_tender_templates,
    load_tender_template,
)
from app.modules.drafting.documents.values import check_values
from app.modules.drafting.documents.xls_fill import XlsFillError
from app.modules.drafting.drafts import (
    WORD_DOCS,
    AfterCommit,
    apply_intake,
    approve_version,
    change_setup,
    make_pdfs,
    make_version,
    new_fields,
    plain_values,
    questions,
    saved_clauses,
    set_fields,
    template_of,
)
from app.modules.drafting.intake import read_tender_details
from app.modules.drafting.schemas import (
    Approve,
    CalculatedRead,
    ClausePreview,
    DraftCreate,
    DraftRead,
    DraftTender,
    EditorRead,
    FieldsUpdate,
    FormatOption,
    HistoryItem,
    ItemsFileRead,
    ItemsNote,
    OfficeOption,
    ReadText,
    SetupOption,
    SetupRead,
    SetupUpdate,
    SubWorkRead,
    TemplateField,
    TemplateRead,
    TemplateStep,
    TranscriptRead,
    UploadChecks,
    VersionRead,
    VersionSummary,
    WordChange,
    WordRead,
    WorkTypeOption,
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


def _template(draft: TenderDraft) -> TenderTemplate:
    template = template_of(draft)
    if template is None:
        raise NotFound("Template not found")
    return template


def _composed(division: str, fmt: str, office: str, work_types: list[str]) -> TenderTemplate:
    template = compose(division, fmt, office, work_types)
    if template is None:
        raise Invalid("Unknown division, office or kind of work, or one picked twice")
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


def _fields_and_steps(t: TenderTemplate) -> tuple[list[TemplateField], list[TemplateStep]]:
    return (
        [TemplateField(**f.__dict__) for f in t.fields],
        [TemplateStep(**s.__dict__) for s in t.steps],
    )


def _setup_view(draft: TenderDraft, template: TenderTemplate) -> dict[str, Any]:
    """The parts of DraftRead that only a draft with a setup has."""
    setup, values = template.setup, plain_values(draft)
    if setup is None:
        return {}
    fields, steps = _fields_and_steps(template)
    entries, items = draft.fields or {}, values.get("items") or {}
    limits = {r.code: r.limits for r in setup.requirements()}
    sub_works = []
    for work in setup.sub_works:
        rows = items.get(work.key) or []
        parsed, problem = parse_items(rows, credits=True)
        sub_works.append(
            SubWorkRead(
                work_type=work.key, title=work.title, items_count=len(rows),
                subtotal=None if problem else figure(total(parsed)),
            )
        )  # fmt: skip
    return {
        "setup": SetupRead(
            division=setup.division.id,
            division_title=setup.division.title,
            dtp_format=setup.format.key,
            office=setup.office.key,
            office_name=setup.office.name,
            work_types=[w.key for w in setup.work_types],
        ),
        "form_fields": fields,
        "steps": steps,
        "calculated": {
            name: CalculatedRead(
                value=values.get(name), rule=ruled.rule,
                overridden=(entries.get(name) or {}).get("source") != "rule",
            )
            for name, ruled in calculate(values, setup).items()
        },
        "sub_works": sub_works,
        "requirements": [
            {**row, "included": row.get("included") is not False,
             "limits": limits.get(row.get("code"), {})}
            for row in values.get("requirements") or []
        ],
    }  # fmt: skip


def _work_option(work: WorkType) -> WorkTypeOption:
    return WorkTypeOption(
        key=work.key, title=work.title, manpower=work.manpower, sub_work=work.sub_work
    )


async def _view(session: AsyncSession, draft: TenderDraft, *, clauses: bool = True) -> DraftRead:
    template = _template(draft)
    errors, warnings = check_values(template, plain_values(draft))
    extra = _setup_view(draft, template)
    if template.setup and clauses:
        extra["clauses_preview"] = [
            ClausePreview(section=c.section, title=c.title, labels=list(c.labels))
            for c in await clauses_for(session, template.setup)
        ]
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
        **extra,
    )


async def _ai_read(
    session: AsyncSession, llm: LLMClient | None, draft: TenderDraft, text: str, user: User
) -> None:
    if llm is None:
        raise Conflict("AI is switched off; fill in the form")
    try:
        intake = await read_tender_details(llm, _template(draft), text)
    except LLMError as exc:
        raise BadGateway(f"AI could not read it: {exc}") from exc
    apply_intake(session, draft, intake, text, user, _template(draft))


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
            fields=_fields_and_steps(t)[0],
            steps=_fields_and_steps(t)[1],
        )
        for t in list_tender_templates()
    ]


async def setup_options(session: AsyncSession, user: User) -> list[SetupOption]:
    department = await session.get(Department, user.department_id) if user.department_id else None
    name = department.name.lower() if department else ""
    return [
        SetupOption(
            division=d.id,
            title=d.title,
            yours=any(word.lower() in name for word in d.department_words),
            formats=[
                FormatOption(key=f.key, title=f.title, sections=[s.key for s in f.sections])
                for f in list_formats(d.id)
            ],
            offices=[OfficeOption(key=o.key, name=o.name, format=o.format) for o in d.offices],
            work_types=[_work_option(w) for w in list_work_types(d.id)],
        )
        for d in list_divisions()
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


async def read_items_file(file: UploadFile) -> ItemsFileRead:
    """Schedule B from the officer's Excel file. Nothing is stored: the rows go back to the form."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise TooLarge(f"The file is larger than {get_settings().max_upload_mb} MB")
    if not data.startswith((b"PK\x03\x04", b"\xd0\xcf\x11\xe0")):  # .xlsx, .xls
        raise UnsupportedFile("Choose an Excel file (.xls or .xlsx)")
    try:
        found = await asyncio.to_thread(read_items, data)
    except ItemsFileError as exc:
        raise Invalid(str(exc)) from exc
    return ItemsFileRead(
        rows=found.rows,
        notes=[ItemsNote(kind=n.kind, item=n.item, text=n.text) for n in found.notes],
        total=figure(found.total),
        file_total=None if found.file_total is None else figure(found.file_total),
    )


async def create_draft(
    body: DraftCreate, session: AsyncSession, user: User, llm: LLMClient | None
) -> DraftRead:
    if body.template_key:
        old = load_tender_template(body.template_key)
        if old is None:
            raise NotFound("Template not found")
        template = old
    else:
        division = load_division(body.division or "")
        office = division.office(body.office or "") if division else None
        template = _composed(
            body.division or "",
            body.dtp_format or (office.format if office else ""),
            body.office or "",
            body.work_types,
        )
    setup = template.setup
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
        division=setup.division.id if setup else None,
        dtp_format=setup.format.key if setup else None,
        office=setup.office.key if setup else None,
        work_types=[w.key for w in setup.work_types] if setup else [],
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
        after={
            "template": template.key,
            "defaults": new_fields(template),
            **({"office": draft.office, "work_types": draft.work_types} if setup else {}),
        },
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
    return [await _view(session, d, clauses=False) for d in await session.scalars(query)]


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
    template = _template(draft)
    types = {f.name: f.type for f in template.fields}
    unknown = set(body.values) - set(types)
    if unknown:
        raise Invalid(f"Unknown fields: {unknown}")
    kinds = {w.key for w in template.setup.sub_works} if template.setup else set()
    for name, value in body.values.items():
        by_work = types[name] == "items" and template.setup is not None
        wanted = dict if by_work else list if types[name] in ("items", "requirements") else str
        if value is not None and not isinstance(value, wanted):
            raise Invalid(f"{name}: not in the expected form")
        if isinstance(value, dict) and (other := set(value) - kinds):
            raise Invalid(f"items: not a kind of work of this tender: {', '.join(sorted(other))}")
    set_fields(session, draft, body.values, user, template)
    await session.commit()
    await session.refresh(draft)
    return await _view(session, draft)


async def update_setup(
    draft_id: uuid.UUID, body: SetupUpdate, session: AsyncSession, user: User
) -> DraftRead:
    """Another office or other kinds of work, until the first documents are made."""
    draft = await _draft(session, user, draft_id)
    if body.revision != draft.revision:
        raise Conflict("The draft changed since you loaded it; reload and retry")
    old = _template(draft)
    if old.setup is None:
        raise Conflict("This draft uses an old format, which has no setup to change")
    if await _versions(session, draft):
        raise Conflict("Documents were already made with this setup; start a new draft instead")
    division = old.setup.division
    office = division.office(body.office or old.setup.office.key)
    new = _composed(
        division.id,
        office.format if office else "",
        office.key if office else "",
        body.work_types or [w.key for w in old.setup.work_types],
    )
    dropped = change_setup(session, draft, old, new, user)
    await session.commit()
    await session.refresh(draft)
    view = await _view(session, draft)
    return view.model_copy(update={"dropped_fields": dropped})


async def generate_documents(
    draft_id: uuid.UUID, session: AsyncSession, user: User, storage: Storage, queue: JobQueue,
    word_first: bool = False,
) -> VersionRead:  # fmt: skip
    """`word_first`: stop at the Word files, for the officer to change them, when this server
    has the Word editor and the draft's documents are Word files."""
    draft = await _draft(session, user, draft_id)
    template = _template(draft)
    errors, _ = check_values(template, plain_values(draft))
    conflicts = (draft.ai_notes or {}).get("conflicts")
    if errors or conflicts:
        raise Invalid(
            {"message": "Answer the open questions first", "errors": errors,
             "conflicts": conflicts},
        )  # fmt: skip
    try:
        version, after = await make_version(
            session, storage, draft, template, user,
            word_first=word_first and template.setup is not None and is_configured(),
        )  # fmt: skip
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
        downloads=sorted(d for d in version.final_files or {} if not d.endswith(_WORD)),
        files=_kinds(template, version),
        word=_word(draft, version),
    )


def _word(draft: TenderDraft, version: TenderDraftVersion) -> WordRead | None:
    if version.word_files is None:
        return None
    return WordRead(
        documents=list(WORD_DOCS),
        editable=version.approved_at is None and version.draft_revision == draft.revision,
        edited=version.word_revision > 1,
        saved_at=version.word_saved_at,
        pdf_ready=version.pdf_revision == version.word_revision,
        changes=[WordChange(**c) for c in version.word_changes or []],
    )


async def open_editor(
    draft_id: uuid.UUID, number: int, doc: str, session: AsyncSession, user: User,
    sign_in_id: uuid.UUID | None, language: str,
) -> EditorRead:  # fmt: skip
    """The Word editor for the DTP or the notice of a version."""
    draft = await _draft(session, user, draft_id)
    version = await _version(session, draft, number)
    return await asyncio.to_thread(
        editing.open_editor, draft, version, doc, user, sign_in_id, language
    )


async def make_version_pdfs(
    draft_id: uuid.UUID, number: int, session: AsyncSession, user: User, storage: Storage,
    queue: JobQueue,
) -> VersionRead:  # fmt: skip
    """The PDFs of the Word files as they are now. The draft's tender appears in Tenders."""
    draft = await _draft(session, user, draft_id)
    version = await _version(session, draft, number)
    await session.refresh(version, with_for_update=True)  # a save waits until this is done
    if version.word_files is None:
        raise Conflict("The PDFs of this version were already made")
    if version.approved_at is not None:
        raise Conflict("This version is already approved")
    if version.draft_revision != draft.revision:
        raise Conflict("The values in the form changed: generate the documents again first")
    template = _template(draft)
    after = await make_pdfs(session, storage, draft, version, template, user)
    await session.commit()
    await _after_commit(storage, queue, after)
    return _version_view(template, draft, version)


_WORD = "_docx"  # "dtp_docx" is the Word file of "dtp"


def _kinds(template: TenderTemplate, version: TenderDraftVersion) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for doc in sorted(version.final_files or {}):
        out.setdefault(doc.removesuffix(_WORD), []).append(template.documents[doc].format)
    return out


async def get_version(
    draft_id: uuid.UUID, number: int, session: AsyncSession, user: User
) -> VersionRead:
    draft = await _draft(session, user, draft_id)
    version = await _version(session, draft, number)
    return _version_view(_template(draft), draft, version)


async def preview(
    draft_id: uuid.UUID, number: int, doc: str, session: AsyncSession, user: User, storage: Storage
) -> StoredFile:
    """The watermarked preview PDF. The BOQ is shown cell by cell in the version instead."""
    draft = await _draft(session, user, draft_id)
    template = _template(draft)
    version = await _version(session, draft, number)
    if doc not in version.preview_files or template.documents[doc].format != "pdf":
        raise NotFound("No preview for this document")
    name = f"DRAFT_v{number}_{doc}.pdf"
    key = version.preview_files[doc]
    if await asyncio.to_thread(storage.exists, key):
        return StoredFile(name, "pdf", storage.iter_chunks(key))
    if version.word_files is not None:  # the preview of an older version is made again
        word = await asyncio.to_thread(storage.read, version.word_files[doc])
        pdf = await asyncio.to_thread(lambda: to_pdf(watermarked(word, PREVIEW_WATERMARK)))
        return StoredFile(name, "pdf", iter([pdf]))
    # Only the newest preview is kept: an older one is made again from its saved values.
    try:
        made = await asyncio.to_thread(
            produce, template, version.values, PREVIEW_WATERMARK, saved_clauses(version)
        )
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
    template = _template(draft)
    version = await _version(session, draft, number)
    await session.refresh(version, with_for_update=True)  # nobody saves the Word file meanwhile
    if version.draft_revision != draft.revision:
        raise Conflict(
            "These documents are older than the current values; generate them again first",
        )
    if version.approved_at is not None:
        raise Conflict("This version is already approved")
    if version.word_files is not None and version.pdf_revision != version.word_revision:
        raise Conflict("Make the PDF of the Word files as they are now first")
    if version.word_changes and not body.accept_changes:
        raise Conflict("Confirm the changes made in the Word files first")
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
    draft_id: uuid.UUID, number: int, doc: str, session: AsyncSession, user: User,
    storage: Storage, kind: str | None = None,
) -> StoredFile:  # fmt: skip
    draft = await _draft(session, user, draft_id)
    template = _template(draft)
    version = await _version(session, draft, number)
    if version.final_files is None:
        raise Conflict("Approve this version before downloading")
    if kind == "docx" and not doc.endswith(_WORD):
        doc += _WORD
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
    return StoredFile(f"Notice{notice}_{doc.removesuffix(_WORD)}.{fmt}", fmt, chunks)


async def check_upload(
    draft_id: uuid.UUID, doc: str | None, file: UploadFile, session: AsyncSession, user: User
) -> UploadChecks:
    """Check a DTP or notice the officer edited in Word against the newest version. The file is
    only read: it is not stored and does not replace the approved documents."""
    draft = await _draft(session, user, draft_id)
    template = _template(draft)
    versions = await _versions(session, draft)
    clauses = saved_clauses(versions[-1]) if versions else None
    if template.setup is None or not clauses:
        raise Conflict("Make the documents first; then an edited Word file can be checked")
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise TooLarge(f"The file is larger than {get_settings().max_upload_mb} MB")
    found = await asyncio.to_thread(check_docx, template, versions[-1].values, clauses, doc, data)
    record_audit(
        session, action="tender_draft.upload_checked", entity_type="tender_draft",
        entity_id=draft.id, actor=user,
        after={"document": found[0]["document"], "version": versions[-1].number, "bytes": len(data),
               "failed": sorted({c["check"] for c in found if not c["ok"]})},
    )  # fmt: skip
    await session.commit()
    return UploadChecks(ok=all(c["ok"] for c in found), checks=found)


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
