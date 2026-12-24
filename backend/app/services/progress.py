"""How far the background work on one bidder is, step by step: the live checklist on screen.

Only reads what the jobs and files already say. The jobs write it with JobContext.show().
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bid, Document, DocumentStatus, Job, Tender
from app.schemas.progress import (
    BidProgress,
    DocumentProgress,
    FileProgress,
    FoundKind,
    RequirementProgress,
    StepState,
)
from app.services import bid_check
from app.services.evaluation import criteria_of

# `quality["ai_status"]` and `quality["parts_status"]` in the words of the screen
STATES: dict[str, StepState] = {
    "queued": "waiting",
    "reading": "running",
    "failed": "failed",
    "done": "done",
    "skipped": "done",
}
CHECKS: dict[str, StepState] = {"checking": "running", "done": "done", "failed": "failed"}
BUSY = ("waiting", "running")
FINDING_PERCENT = 90  # of the time goes into looking at every page; the rest into the details


async def _job(session: AsyncSession, job_id: Any) -> Job | None:
    return (
        await session.get(Job, uuid.UUID(str(job_id)), populate_existing=True) if job_id else None
    )


def percent_done(
    opened: StepState,
    finding: StepState | None,
    pages: int | None,
    pages_read: int,
    documents: list[DocumentProgress],
) -> int:
    """0 until the first page is read, then page by page, then document by document. 100 only
    when nothing is left to do."""
    if opened in BUSY:
        return 0
    ended = sum(d.state not in BUSY for d in documents)
    details = ended / len(documents) if documents else float(finding not in BUSY)
    if finding is None:  # the officer gave the type: only the details are read
        return int(100 * details)
    found = 1.0 if finding not in BUSY else min(pages_read / (pages or 1), 1.0)
    return int(FINDING_PERCENT * found + (100 - FINDING_PERCENT) * details)


async def _file(session: AsyncSession, file: Document, parts: list[Document]) -> FileProgress:
    quality = file.quality
    opened: StepState = "running"
    if "readable" in quality or file.status in (DocumentStatus.PROCESSED, DocumentStatus.FAILED):
        opened = "done" if quality.get("readable", True) else "failed"
    pages = quality.get("pages")
    finding = STATES.get(str(quality.get("parts_status")))
    live: dict[str, Any] = {}
    if finding in BUSY and (job := await _job(session, quality.get("parts_job"))):
        live = job.result or {}
    documents = [
        DocumentProgress(
            id=d.id,
            doc_type=d.doc_type,
            page=d.page_from,
            state=STATES[str(d.quality["ai_status"])],
        )
        for d in (parts or [file])
        if d.quality.get("ai_status") in STATES
    ]
    pages_read = int(pages or 0) if finding == "done" else int(live.get("pages_read") or 0)
    return FileProgress(
        id=file.id,
        filename=file.original_filename,
        pages=pages,
        opened=opened,
        finding=finding,
        pages_read=pages_read,
        found=[FoundKind(**kind) for kind in live.get("found") or []],
        documents=documents,
        percent=percent_done(opened, finding, pages, pages_read, documents),
    )


async def bid_progress(session: AsyncSession, tender: Tender, bid: Bid) -> BidProgress:
    documents = list(
        await session.scalars(
            select(Document)
            .where(Document.bid_id == bid.id)
            .order_by(Document.created_at, Document.page_from, Document.id)
        )
    )
    files = [
        await _file(session, file, [d for d in documents if d.part_of == file.id])
        for file in documents
        if file.part_of is None
    ]
    requirements: list[RequirementProgress] = []
    checking = await bid_check.is_running(session, bid)
    if checking:
        check = bid.ai_check or {}
        job = await _job(session, check.get("job"))
        states = ((job.result if job else None) or {}).get("requirements") or {}
        requirements = [
            RequirementProgress(
                id=c.id, title=c.title, state=CHECKS.get(states.get(str(c.id), ""), "waiting")
            )
            for c in await criteria_of(session, tender, uuid.UUID(check["checklist_id"]))
        ]
    busy = any(
        f.opened in BUSY or f.finding in BUSY or any(d.state in BUSY for d in f.documents)
        for f in files
    )
    return BidProgress(running=busy or checking, files=files, requirements=requirements)
