"""Create tender with AI: describe the tender, answer what's missing, review, approve.

GET    /api/v1/tender-drafts/templates                         formats officers can use
GET    /api/v1/tender-drafts/setup-options                     divisions, offices, kinds of work
GET    /api/v1/tender-drafts/ai                                is the AI switched on?
POST   /api/v1/tender-drafts/transcribe                        speech -> editable text
POST   /api/v1/tender-drafts/read-items                        Schedule B from an Excel file
POST   /api/v1/tender-drafts                                   start (optionally with text)
GET    /api/v1/tender-drafts                                   my department's drafts
GET    /api/v1/tender-drafts/{id}                              values, questions, versions
POST   /api/v1/tender-drafts/{id}/read                         AI reads more / corrected text
PATCH  /api/v1/tender-drafts/{id}/fields                       officer sets or corrects values
PATCH  /api/v1/tender-drafts/{id}/setup                        other office or kinds of work
POST   /api/v1/tender-drafts/{id}/generate                     make DTP + notice + BOQ; the
                                                               draft's tender appears in Tenders
                                                               (?word_first=true: Word files,
                                                               to change before the PDF)
POST   /api/v1/tender-drafts/{id}/versions/{n}/editor/{doc}    open one in the Word editor
POST   /api/v1/tender-drafts/{id}/versions/{n}/pdf             make the PDFs of the Word files
GET    /api/v1/tender-drafts/{id}/versions/{n}                 what was inserted where, checks
GET    /api/v1/tender-drafts/{id}/versions/{n}/preview/{doc}   watermarked PDF (dtp, notice)
POST   /api/v1/tender-drafts/{id}/versions/{n}/approve         officer approves this version
GET    /api/v1/tender-drafts/{id}/versions/{n}/download/{doc}  final file, approved only
                                                               (?format=docx: the Word file)
POST   /api/v1/tender-drafts/{id}/check-upload                 the officer's edited Word file
GET    /api/v1/tender-drafts/{id}/history                      every change, who and when

For tender officers and admins, within their own department.
"""

import uuid
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import StreamingResponse

from app.core.db import SessionDep
from app.infrastructure.ai.llm import LLMClient, get_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import User, UserRole
from app.modules.drafting import service
from app.modules.drafting.documents.generate import CONTENT_TYPES
from app.modules.drafting.schemas import (
    AiState,
    Approve,
    DraftCreate,
    DraftRead,
    EditorRead,
    FieldsUpdate,
    HistoryItem,
    ItemsFileRead,
    ReadText,
    SetupOption,
    SetupUpdate,
    TemplateRead,
    TranscriptRead,
    UploadChecks,
    VersionRead,
)
from app.modules.identity.dependencies import SignInId, require_roles
from app.modules.jobs.service import JobQueue

router = APIRouter(prefix="/tender-drafts", tags=["create tender with AI"])

Officer = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.TENDER_OFFICER))]
LLMDep = Annotated[LLMClient | None, Depends(get_llm)]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


# --- shapes ---------------------------------------------------------------------------------


# --- helpers --------------------------------------------------------------------------------


def _stream(file: service.StoredFile) -> StreamingResponse:
    return StreamingResponse(
        file.chunks,
        media_type=CONTENT_TYPES[file.format],
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(file.name)}"},
    )


# --- templates and speech -------------------------------------------------------------------


@router.get("/templates", response_model=list[TemplateRead])
async def templates(_user: Officer) -> list[TemplateRead]:
    return await service.templates(_user)


@router.get("/setup-options", response_model=list[SetupOption])
async def setup_options(session: SessionDep, user: Officer) -> list[SetupOption]:
    """What a new draft is started with: its division, office and kinds of work."""
    return await service.setup_options(session, user)


@router.get("/ai", response_model=AiState)
async def ai_state(_user: Officer, llm: LLMDep) -> AiState:
    return AiState(ai_on=llm is not None)


@router.post("/transcribe", response_model=TranscriptRead)
async def transcribe(
    session: SessionDep, user: Officer, llm: LLMDep, audio: Annotated[UploadFile, File()]
) -> TranscriptRead:
    """Turn a recording into text. The recording is not stored anywhere."""
    return await service.transcribe(session, user, llm, audio)


@router.post("/read-items", response_model=ItemsFileRead)
async def read_items_file(_user: Officer, file: Annotated[UploadFile, File()]) -> ItemsFileRead:
    """The items of an estimate in Excel, for the form's table. The file is not stored."""
    return await service.read_items_file(file)


# --- drafts ---------------------------------------------------------------------------------


@router.post("", response_model=DraftRead, status_code=status.HTTP_201_CREATED)
async def create_draft(
    body: DraftCreate, session: SessionDep, user: Officer, llm: LLMDep
) -> DraftRead:
    return await service.create_draft(body, session, user, llm)


@router.get("", response_model=list[DraftRead])
async def list_drafts(session: SessionDep, user: Officer) -> list[DraftRead]:
    return await service.list_drafts(session, user)


@router.get("/{draft_id}", response_model=DraftRead)
async def get_draft(draft_id: uuid.UUID, session: SessionDep, user: Officer) -> DraftRead:
    return await service.get_draft(draft_id, session, user)


@router.post("/{draft_id}/read", response_model=DraftRead)
async def read_more(
    draft_id: uuid.UUID, body: ReadText, session: SessionDep, user: Officer, llm: LLMDep
) -> DraftRead:
    """The AI reads (more, or corrected) text. Values the officer set themselves stay."""
    return await service.read_more(draft_id, body, session, user, llm)


@router.patch("/{draft_id}/fields", response_model=DraftRead)
async def update_fields(
    draft_id: uuid.UUID, body: FieldsUpdate, session: SessionDep, user: Officer
) -> DraftRead:
    return await service.update_fields(draft_id, body, session, user)


@router.patch("/{draft_id}/setup", response_model=DraftRead)
async def update_setup(
    draft_id: uuid.UUID, body: SetupUpdate, session: SessionDep, user: Officer
) -> DraftRead:
    """Only until the first documents are made. Values without a place any more are dropped."""
    return await service.update_setup(draft_id, body, session, user)


@router.post(
    "/{draft_id}/generate", response_model=VersionRead, status_code=status.HTTP_201_CREATED
)
async def generate_documents(
    draft_id: uuid.UUID, session: SessionDep, user: Officer, storage: StorageDep,
    queue: QueueDep, word_first: bool = False,
) -> VersionRead:  # fmt: skip
    """`word_first`: stop at the Word files, which the officer may change before the PDF."""
    return await service.generate_documents(draft_id, session, user, storage, queue, word_first)


@router.post("/{draft_id}/versions/{number}/editor/{doc}", response_model=EditorRead)
async def open_editor(
    draft_id: uuid.UUID, number: int, doc: Literal["dtp", "notice"], session: SessionDep,
    user: Officer, sign_in: SignInId, language: Literal["en", "mr"] = "en",
) -> EditorRead:  # fmt: skip
    """The Word editor for this document, with a key for it."""
    return await service.open_editor(draft_id, number, doc, session, user, sign_in, language)


@router.post("/{draft_id}/versions/{number}/pdf", response_model=VersionRead)
async def make_pdf(
    draft_id: uuid.UUID, number: int, session: SessionDep, user: Officer, storage: StorageDep,
    queue: QueueDep,
) -> VersionRead:  # fmt: skip
    """Make the PDFs of the Word files as they are now, and list what the officer changed."""
    return await service.make_version_pdfs(draft_id, number, session, user, storage, queue)


@router.get("/{draft_id}/versions/{number}", response_model=VersionRead)
async def get_version(
    draft_id: uuid.UUID, number: int, session: SessionDep, user: Officer
) -> VersionRead:
    return await service.get_version(draft_id, number, session, user)


@router.get("/{draft_id}/versions/{number}/preview/{doc}")
async def preview(
    draft_id: uuid.UUID, number: int, doc: str, session: SessionDep, user: Officer,
    storage: StorageDep,
) -> StreamingResponse:  # fmt: skip
    """The watermarked preview PDF. The BOQ is shown cell by cell in the version instead."""
    return _stream(await service.preview(draft_id, number, doc, session, user, storage))


@router.post("/{draft_id}/versions/{number}/approve", response_model=VersionRead)
async def approve(
    draft_id: uuid.UUID, number: int, body: Approve, session: SessionDep, user: Officer,
    storage: StorageDep, queue: QueueDep,
) -> VersionRead:  # fmt: skip
    return await service.approve(draft_id, number, body, session, user, storage, queue)


@router.get("/{draft_id}/versions/{number}/download/{doc}")
async def download(
    draft_id: uuid.UUID, number: int, doc: str, session: SessionDep, user: Officer,
    storage: StorageDep, format: Literal["pdf", "docx"] | None = None,
) -> StreamingResponse:  # fmt: skip
    return _stream(await service.download(draft_id, number, doc, session, user, storage, format))


@router.post("/{draft_id}/check-upload", response_model=UploadChecks)
async def check_upload(
    draft_id: uuid.UUID, session: SessionDep, user: Officer, file: Annotated[UploadFile, File()],
    doc: Literal["dtp", "notice"] | None = None,
) -> UploadChecks:  # fmt: skip
    """The same checks for a document the officer edited in Word. Without `doc`, the file's own
    text tells whether it is the DTP or the notice. The file is not stored."""
    return await service.check_upload(draft_id, doc, file, session, user)


@router.get("/{draft_id}/history", response_model=list[HistoryItem])
async def history(draft_id: uuid.UUID, session: SessionDep, user: Officer) -> list[HistoryItem]:
    return await service.history(draft_id, session, user)
