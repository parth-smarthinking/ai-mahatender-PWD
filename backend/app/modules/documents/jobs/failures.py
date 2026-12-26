"""What a failed job means for the file it was reading."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, DocumentStatus, Job
from app.modules.documents.jobs.inspect_document import StoredFileError


async def document_job_failed(session: AsyncSession, job: Job, exc: Exception | None) -> None:
    """The file is marked too, so the officer sees it. The runner commits."""
    document = await session.get(Document, uuid.UUID(job.payload["document_id"]))
    if document is None:
        return
    if job.kind == "document.find_parts":
        document.quality = {**document.quality, "parts_status": "failed"}
        return
    document.status = DocumentStatus.FAILED
    if job.kind == "document.extract":
        # The AI failed, but the file itself passed inspection: people can still use it.
        if not isinstance(exc, StoredFileError) and document.quality.get("readable"):
            document.status = DocumentStatus.PROCESSED
        document.quality = {**document.quality, "ai_status": "failed"}
