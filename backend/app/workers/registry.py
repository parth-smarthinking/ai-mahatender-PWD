"""The kinds of background job: which feature does each one, and what it does when one fails.

The names are stored in the `jobs` table and wait there across releases: never rename one.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Job
from app.modules.checklists.jobs.criteria_from_nit import criteria_from_nit
from app.modules.checklists.jobs.read_checklist_values import read_checklist_values
from app.modules.checklists.jobs.read_requirements import read_requirements_job
from app.modules.documents.jobs.extract_document import extract_document_job
from app.modules.documents.jobs.failures import document_job_failed
from app.modules.documents.jobs.find_parts import find_parts_job
from app.modules.documents.jobs.follow_ups import SIGNATURES
from app.modules.documents.jobs.inspect_document import inspect_document
from app.modules.documents.jobs.read_page_words import KIND as PAGE_WORDS
from app.modules.documents.jobs.read_page_words import read_page_words
from app.modules.evaluation.jobs.check_bid import check_bid_failed, check_bid_job
from app.modules.jobs.context import JobContext
from app.modules.shortfalls.jobs.send_email import send_shortfall_email, shortfall_email_failed
from app.modules.signatures.jobs.find_signatures import find_signatures_job

Handler = Callable[[JobContext], Awaitable[dict[str, Any]]]
# Called with the failed job (its error is set) and the exception, or None if it was cut off.
# It changes the feature's own rows; the runner commits them together with the job.
FailureHandler = Callable[[AsyncSession, Job, Exception | None], Awaitable[None]]


@dataclass(frozen=True)
class JobKind:
    run: Handler
    failed: FailureHandler | None = None
    # Cut off, it may have done its work (an email may have gone out): a person decides
    # whether it is done again, never the worker.
    once: bool = False


KINDS: dict[str, JobKind] = {
    "document.inspect": JobKind(inspect_document, document_job_failed),
    "document.extract": JobKind(extract_document_job, document_job_failed),
    "document.find_parts": JobKind(find_parts_job, document_job_failed),
    # Without its words or signatures a file is as good as before: these can be read later
    PAGE_WORDS: JobKind(read_page_words),
    SIGNATURES: JobKind(find_signatures_job),
    "bid.check": JobKind(check_bid_job, check_bid_failed),
    "tender.criteria_from_nit": JobKind(criteria_from_nit),
    "tender.checklist_values": JobKind(read_checklist_values),
    "tender.requirements": JobKind(read_requirements_job),
    "shortfall.email": JobKind(send_shortfall_email, shortfall_email_failed, once=True),
}
