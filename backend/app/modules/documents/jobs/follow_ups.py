"""Work of another feature that document processing starts when it is done with a file.

Only the kind is named here: the job itself belongs to that feature (app/workers/registry.py)."""

from sqlalchemy import select

from app.models import Document, Job, JobStatus
from app.modules.documents.page_words import SHOWN
from app.modules.jobs.context import JobContext

SIGNATURES = "document.signatures"  # app/modules/signatures/jobs/find_signatures.py


async def find_signatures_after(ctx: JobContext, document: Document) -> None:
    """Start it for a bidder's file, unless that was done before or is going on."""
    if document.bid_id is None or document.content_type not in SHOWN:
        return
    before = select(Job.id).where(
        Job.kind == SIGNATURES,
        Job.status != JobStatus.FAILED,
        Job.payload["document_id"].astext == str(document.id),
    )
    if await ctx.session.scalar(before.limit(1)) is None:
        ctx.start_after(SIGNATURES, {"document_id": str(document.id)})
