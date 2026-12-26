"""Job "tender.checklist_values": read the tender notice's values before the officer opens the
checklist (app/modules/checklists/ahead.py). It changes no checklist."""

import uuid
from typing import Any

from app.models import Tender
from app.modules.checklists.ahead import Ahead
from app.modules.checklists.starter import read_notice
from app.modules.checklists.versions import source_documents, suggest_clauses
from app.modules.jobs.context import JobContext


async def read_checklist_values(ctx: JobContext) -> dict[str, Any]:
    tender = await ctx.session.get(Tender, uuid.UUID(ctx.job.payload["tender_id"]))
    if tender is None:
        raise LookupError("tender no longer exists")
    documents = await source_documents(ctx.session, tender.id)
    clauses = await suggest_clauses(ctx.storage, documents)
    notice = await read_notice(ctx.llm, ctx.storage, documents)
    return Ahead(clauses, notice).as_json()
