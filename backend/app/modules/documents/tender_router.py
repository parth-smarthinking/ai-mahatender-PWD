"""Tender and bid document uploads, review, and document parts."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status

from app.core.db import SessionDep
from app.infrastructure.ai.llm import LLMClient, get_bidder_llm, get_llm
from app.infrastructure.queue.celery_queue import get_job_queue
from app.infrastructure.storage.s3 import Storage, get_storage
from app.models import Document
from app.modules.documents import service
from app.modules.documents.fact_schemas import DocumentType, ReviewedFacts
from app.modules.documents.schemas import DocumentParts, DocumentRead, DocumentUploaded
from app.modules.identity.dependencies import Officer, Staff
from app.modules.jobs.service import JobQueue

router = APIRouter(prefix="/tenders", tags=["tenders"])

StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[JobQueue, Depends(get_job_queue)]


LLMDep = Annotated[LLMClient | None, Depends(get_bidder_llm)]  # None: AI off for bidder files


DocType = Annotated[str | None, Form(pattern=r"^[a-z][a-z0-9_]{2,79}$")]


@router.post(
    "/{tender_id}/documents",
    response_model=DocumentUploaded,
    status_code=status.HTTP_201_CREATED,
)
async def upload_tender_document(
    tender_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    file: Annotated[UploadFile, File()],
    doc_type: DocType = None,
) -> DocumentUploaded:
    return await service.upload_tender_document(
        tender_id, session, storage, queue, user, file, doc_type
    )


@router.post(
    "/{tender_id}/bids/{bid_id}/documents",
    response_model=DocumentUploaded,
    status_code=status.HTTP_201_CREATED,
)
async def upload_bid_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    queue: QueueDep,
    user: Officer,
    tender_llm: Annotated[LLMClient | None, Depends(get_llm)],
    file: Annotated[UploadFile, File()],
    doc_type: DocType = None,
) -> DocumentUploaded:
    return await service.upload_bid_document(
        tender_id, bid_id, session, storage, queue, user, tender_llm, file, doc_type
    )


@router.put("/{tender_id}/bids/{bid_id}/documents/{document_id}/facts", response_model=DocumentRead)
async def review_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: ReviewedFacts,
    session: SessionDep,
    user: Officer,
) -> Document:
    return await service.review_document(tender_id, bid_id, document_id, body, session, user)


@router.put("/{tender_id}/bids/{bid_id}/documents/{document_id}/type", response_model=DocumentRead)
async def set_document_type(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentType,
    session: SessionDep,
    user: Officer,
    queue: QueueDep,
    llm: LLMDep,
) -> Document:
    """The officer says what kind of document a file is. If the AI read it as something else,
    it reads the file again as this type."""
    return await service.set_document_type(
        tender_id, bid_id, document_id, body, session, user, queue, llm
    )


@router.put(
    "/{tender_id}/bids/{bid_id}/documents/{document_id}/parts", response_model=list[DocumentRead]
)
async def set_document_parts(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DocumentParts,
    session: SessionDep,
    user: Officer,
    queue: QueueDep,
    llm: LLMDep,
) -> list[Document]:
    """The officer says which pages of an uploaded PDF are which document. A document whose
    type and pages stay the same keeps what was read and answered about it."""
    return await service.set_document_parts(
        tender_id, bid_id, document_id, body, session, user, queue, llm
    )


@router.post(
    "/{tender_id}/bids/{bid_id}/documents/{document_id}/parts/find",
    response_model=DocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def find_document_parts(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    session: SessionDep,
    user: Officer,
    queue: QueueDep,
    llm: LLMDep,
) -> Document:
    """The AI looks for the documents in this file again, in the background."""
    return await service.find_document_parts(
        tender_id, bid_id, document_id, session, user, queue, llm
    )


@router.delete(
    "/{tender_id}/bids/{bid_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_bid_document(
    tender_id: uuid.UUID,
    bid_id: uuid.UUID,
    document_id: uuid.UUID,
    session: SessionDep,
    storage: StorageDep,
    user: Officer,
) -> None:
    """Remove a file uploaded by mistake, with the documents inside it. Not once the bidder's
    result is final. The audit log keeps its name and fingerprint, and what the AI read in it
    is kept for when the same file is uploaded again."""
    await service.delete_bid_document(tender_id, bid_id, document_id, session, storage, user)


@router.get("/{tender_id}/documents", response_model=list[DocumentRead])
async def list_documents(
    tender_id: uuid.UUID,
    session: SessionDep,
    user: Staff,
    bid_id: uuid.UUID | None = None,
) -> list[Document]:
    return await service.list_documents(tender_id, session, user, bid_id)
