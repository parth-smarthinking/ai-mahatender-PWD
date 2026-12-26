"""Job "bid.check": compare one bidder's files with every requirement of the checklist.

1. A file whose pages were not read yet is read once; the notes are kept.
2. The AI compares the notes with the checklist (app/modules/evaluation/match.py).
3. What it did not find, or doubts, gets a second look (app/modules/evaluation/second_look.py).
4. The rules run again with those answers. The officer still decides.

If exactly this comparison was made before (the same files, bidder and checklist), its answers
are used again and steps 2 and 3 are skipped (app/modules/evaluation/reuse.py).
"""

import asyncio
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.criteria.doc_types import load_document_types
from app.infrastructure.ai.llm import Content, LLMClient, LLMResult, Transcript
from app.models import (
    Bid,
    BidStatus,
    Company,
    Document,
    DocumentStatus,
    Job,
    Tender,
    TenderChecklist,
)
from app.modules.documents.fact_schemas import TECHNICAL_TYPES
from app.modules.documents.jobs.find_parts import read_notes
from app.modules.documents.reuse import notes_key, reused_notes
from app.modules.evaluation.bid_check import INFORMATION, fingerprint, requirements_for, uploads
from app.modules.evaluation.facts import bid_facts, checklist_tender_facts
from app.modules.evaluation.match import NotedPage, Requirement, documents_of, match_requirements
from app.modules.evaluation.results import criteria_of, evaluate_bid
from app.modules.evaluation.reuse import check_key, keep_check, reused_check
from app.modules.evaluation.second_look import second_look
from app.modules.jobs.context import JobContext
from app.modules.tenders.locking import lock_tender
from app.pipelines.find_parts import read_empty, type_list
from app.pipelines.pages import page_picture

OPEN = (
    BidStatus.SUBMITTED,
    BidStatus.UNDER_EVALUATION,
    BidStatus.CLARIFICATION_REQUESTED,
    BidStatus.SHORTFALL,
)
INFO_PREFIX = "info:"


class _Watched:
    """The AI, remembering if any question went without an answer: the comparison then goes on
    with what it has, but it is not kept for another time."""

    def __init__(self, inner: LLMClient) -> None:
        self.inner = inner
        self.failed = False

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        try:
            return await self.inner.complete_json(
                system=system, content=content, schema_name=schema_name, schema=schema, model=model
            )
        except Exception:
            self.failed = True
            raise

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        return await self.inner.transcribe(audio=audio, filename=filename, prompt=prompt)


async def _notes(ctx: JobContext, document: Document) -> dict[str, Any]:
    """The notes of a file's pages, reading them now if that was not done before."""
    await ctx.session.refresh(document, ["page_notes"])
    saved = document.page_notes
    if saved and saved.get("sha256") == document.sha256:
        return saved
    names = {t.id: t.label for t in load_document_types().values()}
    types = type_list(names, set(TECHNICAL_TYPES))
    key = notes_key(document, types)
    reused = await reused_notes(ctx.session, document, key)  # the same file, read before
    if reused is not None:
        document.page_notes = reused
        await ctx.session.commit()
        return reused
    llm = ctx.llm_for(document)
    assert llm is not None
    saved = await read_notes(ctx, document, llm, types, key)
    document.page_notes = saved
    await ctx.session.commit()  # paid for: keep it even if a later step fails
    return saved


async def _fill_empty(ctx: JobContext, document: Document, notes: dict[str, Any]) -> dict[str, Any]:
    """A page left without notes by a lost connection is read now: what is asked for may be
    on it, and "not found" would be wrong."""
    if all(str(p.get("notes") or "").strip() for p in notes["pages"]):
        return notes
    llm = ctx.llm_for(document)
    assert llm is not None
    data = await asyncio.to_thread(ctx.storage.read, document.storage_key)

    async def picture(page: int) -> bytes | None:
        return await asyncio.to_thread(page_picture, data, document.content_type, page, "PNG")

    filled = {**notes, "pages": [dict(p) for p in notes["pages"]]}
    if await read_empty(llm, filled["pages"], picture):
        document.page_notes = filled
        await ctx.session.commit()
    return filled


async def check_bid_job(ctx: JobContext) -> dict[str, Any]:
    session = ctx.session
    bid = await session.get(Bid, uuid.UUID(ctx.job.payload["bid_id"]))
    checklist = await session.get(TenderChecklist, uuid.UUID(ctx.job.payload["checklist_id"]))
    if bid is None or checklist is None:
        raise LookupError("the bid or its checklist no longer exists")
    files = await uploads(session, bid.id)
    if not files or ctx.llm_for(files[0]) is None:
        await _finish(ctx, bid.id, {"status": "skipped"})
        return {"skipped": "AI is off for bidder files"}
    tender = await session.get(Tender, bid.tender_id)
    company = await session.get(Company, bid.company_id)
    assert tender is not None and company is not None
    before = fingerprint(files)

    pages: list[NotedPage] = []
    unread: list[dict[str, Any]] = []  # shown to the officer: not read, or hard to read
    not_seen = 0  # pages the AI never saw: what is asked for may be on one of them
    for number, document in enumerate(files, 1):
        if document.status is not DocumentStatus.PROCESSED:
            unread.append({"filename": document.original_filename, "pages": []})
            not_seen += 1
            continue
        notes = await _notes(ctx, document)
        notes = await _fill_empty(ctx, document, notes)
        documents = documents_of(notes["parts"], number)
        pages += [
            NotedPage(
                f"F{number}-P{p['page']}",
                str(document.id),
                document.original_filename,
                p["page"],
                p["notes"],
                p["readable"],
                documents.get(p["page"], ""),
            )
            for p in notes["pages"]
        ]
        hard = [p["page"] for p in notes["pages"] if not p["readable"]]
        missing = sorted({*notes["unread"], *hard})
        not_seen += len(notes["unread"])
        if missing:
            unread.append({"filename": document.original_filename, "pages": missing})
        ctx.job.progress = 5 + 45 * number // len(files)
        await session.commit()

    criteria = await criteria_of(session, tender, checklist.id)
    tender_values = checklist_tender_facts(checklist)
    await session.refresh(bid, ["company"])
    read = await bid_facts(session, bid, reviewed=True)  # as evaluate_bid reads them
    low = get_settings().ai_low_confidence
    requirements = requirements_for(criteria, tender_values, read, low)
    requirements += [Requirement(f"{INFO_PREFIX}{k}", v) for k, v in INFORMATION.items()]
    values = checklist.tender_values
    facts = (
        f"Bidder as entered by the officer: {company.name} (may be a short form; the PAN and "
        f"GST pages give the full name)\n"
        f"Tender: {tender.reference_no}, {tender.title}\n"
        f"Estimated cost: Rs. {values['estimated_cost']}; closing date: {values['bid_end']}"
    )
    if read.former_names:
        facts += (
            f"\nFormer name of the bidder, shown by its certificate of change of name: "
            f"{'; '.join(read.former_names)}. Papers in that name are the bidder's own"
        )
    allowed = ctx.llm_for(files[0])
    assert allowed is not None
    llm = _Watched(allowed)
    states: dict[str, str] = {}  # requirement -> "checking", "done" or "failed"

    async def progress(keys: list[str], state: str) -> None:
        states.update({key: state for key in keys if not key.startswith(INFO_PREFIX)})
        finished = sum(s != "checking" for s in states.values())
        await ctx.show(50 + 40 * finished // max(len(criteria), 1), {"requirements": dict(states)})

    key = check_key(facts, requirements, pages, files)
    reused = await reused_check(session, key, requirements, files)
    if reused is not None:
        matching = reused
        await progress([r.key for r in requirements], "done")
    else:
        matching = await match_requirements(llm, facts, requirements, pages, progress)
    settings = get_settings()
    if settings.ai_second_look and reused is None:
        await ctx.show(90, {"requirements": dict(states)})
        # A requirement with a rule of its own is decided by the rule, not by this answer
        ruled = {str(c.id) for c in criteria if c.check not in (None, "required_documents")}
        open_ones = [
            r for r in requirements if r.key not in ruled and not r.key.startswith(INFO_PREFIX)
        ]
        by_id = {str(d.id): d for d in files}
        stored: dict[str, bytes] = {}
        reading = asyncio.Lock()  # each file is fetched once

        async def picture(document_id: str, page: int) -> bytes | None:
            document = by_id[document_id]
            async with reading:
                if document_id not in stored:
                    stored[document_id] = await asyncio.to_thread(
                        ctx.storage.read, document.storage_key
                    )
            return await asyncio.to_thread(
                page_picture, stored[document_id], document.content_type, page, "PNG"
            )

        await second_look(llm, settings.ai_model_hard, facts, open_ones, pages, matching, picture)
    if reused is None and not llm.failed and not matching.failed:
        await keep_check(session, key, matching, requirements, files)  # paid for: committed below
    ctx.job.progress = 95
    await session.commit()

    await lock_tender(session, tender)
    bid = await session.get(Bid, bid.id, with_for_update=True, populate_existing=True)
    if bid is None:
        raise LookupError("the bid no longer exists")
    if fingerprint(await uploads(session, bid.id)) != before or (
        (bid.ai_check or {}).get("job") != str(ctx.job.id)
    ):
        return {"skipped": "the files changed meanwhile"}
    info = {
        key.removeprefix(INFO_PREFIX): answer
        for key, answer in matching.answers.items()
        if key.startswith(INFO_PREFIX)
    }
    bid.ai_check = {
        **(bid.ai_check or {}),
        "status": "done",
        "answers": {k: a for k, a in matching.answers.items() if not k.startswith(INFO_PREFIX)},
        "information": info,
        "unread": unread,
        "not_seen": not_seen,
        "not_answered": sorted(k for k in matching.failed if not k.startswith(INFO_PREFIX)),
        "pages": len(pages),
        "models": matching.models,
        "input_tokens": matching.input_tokens,
        "output_tokens": matching.output_tokens,
    }
    if bid.status in OPEN and not bid.verification_dirty and checklist.superseded_at is None:
        await session.refresh(bid, ["company"])
        await evaluate_bid(
            session, tender, bid, criteria, checklist=checklist, documents_complete=True
        )
    return {
        "requirements": len(requirements),
        "pages": len(pages),
        "not_answered": len(matching.failed),
        "reused": reused is not None,
        "input_tokens": matching.input_tokens,
        "output_tokens": matching.output_tokens,
    }


async def _finish(ctx: JobContext, bid_id: uuid.UUID, values: dict[str, Any]) -> None:
    bid = await ctx.session.get(Bid, bid_id, with_for_update=True, populate_existing=True)
    if bid is not None and (bid.ai_check or {}).get("job") == str(ctx.job.id):
        bid.ai_check = {**(bid.ai_check or {}), **values}


async def check_bid_failed(session: AsyncSession, job: Job, exc: Exception | None) -> None:
    """The officer can start the comparison again. The runner commits."""
    bid = await session.get(Bid, uuid.UUID(job.payload["bid_id"]), with_for_update=True)
    if bid is not None and (bid.ai_check or {}).get("job") == str(job.id):
        bid.ai_check = {**(bid.ai_check or {}), "status": "failed"}
