"""The AI's suggested requirements of a tender, and putting them on the draft checklist.

The clear ones are ticked by the system (`add_clear`). The officer is only asked about the
rest: a value that is not clear, words read from a picture, or a requirement that is only in
the general conditions.
"""

import re
import uuid
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.checks import validate_params
from app.criteria.template import load_template
from app.criteria.verification import NOT_IN_FILES
from app.models import Criterion, CriterionMethod, Document, Job, JobStatus, Tender, User
from app.services.audit import record_audit
from app.services.checklist_starter import STARTERS, not_asked
from app.services.checklists import (
    active_checklist,
    draft_criteria,
    lock_tender,
    snapshot,
    source_documents,
)

KIND = "tender.requirements"
STUCK_AFTER = timedelta(minutes=20)  # a worker that stopped leaves its job "running"
ROUTES = ("one_work_percent", "two_works_percent", "three_works_percent")
WORKS = ("verified_experience", "similar_works")
# What a contradiction the AI reports calls each payment
PAYMENTS = {
    "tender_fee": r"tender (?:form )?fee|cost of (?:the )?tender|(?:blank )?tender form",
    "earnest_money": r"earnest money|\be\.?m\.?d\b|bid security",
}
IF_APPLICABLE = " (if applicable)"  # added to the title of a conditional requirement
# "Everything on the list": no paper of its own, so it could only repeat the other lines
ALL_PAPERS = re.compile(
    r"\ball (?:the )?(?:required |necessary )?(?:documents|papers|certificates)\b.{0,40}"
    r"\b(?:list|mention|specif|requir|state)|"
    r"documents in support of (?:the )?(?:qualif|eligib)",
    re.IGNORECASE,
)
SMALLEST_AMOUNT = 100  # a smaller number in a contradiction is a page or a percentage


async def latest_job(session: AsyncSession, tender: Tender) -> Job | None:
    return await session.scalar(
        select(Job)
        .where(Job.kind == KIND, Job.payload["tender_id"].astext == str(tender.id))
        .order_by(Job.created_at.desc())
        .limit(1)
    )


def is_running(job: Job | None) -> bool:
    return (
        job is not None
        and job.status in (JobStatus.QUEUED, JobStatus.RUNNING)
        and datetime.now(UTC) - job.created_at < STUCK_AFTER
    )


async def current_reading(session: AsyncSession, tender: Tender) -> dict[str, Any] | None:
    """The latest reading of all the tender papers, if it finished and the papers have not
    changed since; else None."""
    job = await latest_job(session, tender)
    if job is None or job.status is not JobStatus.SUCCEEDED or not job.result:
        return None
    return job.result if await is_current(session, tender, job) else None


def fingerprint(documents: list[Document]) -> list[str]:
    return sorted(document.sha256 for document in documents)


async def is_current(session: AsyncSession, tender: Tender, job: Job) -> bool:
    documents = await source_documents(session, tender.id)
    return bool(job.payload.get("files") == fingerprint(documents))


def added_ids(draft: list[Criterion]) -> set[str]:
    return {str((c.nit_evidence or {}).get("suggestion")) for c in draft}


def _letters(text: Any) -> str:
    return "".join(ch for ch in str(text or "").casefold() if ch.isalnum())


def is_added(job: Job, s: dict[str, Any], draft: list[Criterion]) -> bool:
    """Is it on the checklist already, from this reading or an earlier one?"""
    if suggestion_id(job, s) in added_ids(draft):
        return True
    if s["kind"] != "other":
        same = [c for c in draft if c.check == s["kind"] and c.source == "nit_ai"]
        return any(all(c.params.get(k) == v for k, v in s["params"].items()) for c in same)
    words = _letters(s["quote"])
    for c in draft:
        earlier = _letters((c.nit_evidence or {}).get("quote"))
        alike = bool(earlier) and SequenceMatcher(None, earlier, words).ratio() > 0.75
        # The same paper asked for in the same words by another tender file is one requirement.
        if alike and c.title.removesuffix(IF_APPLICABLE) == s["title"].removesuffix(IF_APPLICABLE):
            return True
        # One sentence may ask for two things ("tender fee and affidavit"): the same words
        # mean the same requirement only for another paper, found by an earlier reading.
        found_by = str((c.nit_evidence or {}).get("suggestion"))
        if c.check not in (None, "required_documents") or found_by.startswith(f"{job.id}:"):
            continue
        clause = c.clause or {}
        if (str(clause.get("document_id")), clause.get("page")) != (s["document_id"], s["page"]):
            continue
        if alike:
            return True
    return False


def _amounts(text: str) -> set[float]:
    numbers = (float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text))
    return {n for n in numbers if n >= SMALLEST_AMOUNT}


def contested(reading: dict[str, Any]) -> set[str]:
    """The payments for which the tender papers give two different amounts."""
    found = set()
    for text in reading.get("conflicts") or []:
        amounts = _amounts(text)
        if len(amounts) < 2:
            continue
        found |= {kind for kind, name in PAYMENTS.items() if re.search(name, text, re.IGNORECASE)}
        for s in reading.get("suggestions") or []:
            if s["kind"] in PAYMENTS and s["params"].get("required_amount") in amounts:
                found.add(s["kind"])
    return found


def is_unclear(s: dict[str, Any], reading: dict[str, Any], draft: list[Criterion]) -> bool:
    """Only the officer can say which value is right: the papers give two amounts, or another
    value than the one already entered for this tender (a standard value may be replaced)."""
    if s["kind"] in contested(reading):
        return True
    same = WORKS if s["kind"] in WORKS else (s["kind"],)
    existing = next((c for c in draft if c.check in same), None)
    if existing is None or existing.needs_verification:
        return False
    entered = existing.params
    return any(entered.get(k) is not None and entered[k] != v for k, v in s["params"].items())


def suggestion_id(job: Job, suggestion: dict[str, Any]) -> str:
    return f"{job.id}:{suggestion['key']}"


def _evidence(job: Job, s: dict[str, Any], from_template: list[str]) -> dict[str, Any]:
    return {
        "document_id": s["document_id"],
        "page": s["page"],
        "quote": s["quote"],
        "confidence": None,
        "from_nit": list(s["params"]),
        "from_template": from_template,
        "quote_checked": s["quote_checked"],
        "suggestion": suggestion_id(job, s),
        "area": s.get("area") or None,
    }


def _merged(check: str, current: dict[str, Any], found: dict[str, Any]) -> dict[str, Any]:
    params = {**current, **found}
    if check in WORKS and any(name in found for name in ROUTES):
        # The tender's own routes replace the standard ones; the rest is not asked for.
        for name in (*ROUTES, "similar_work_lookback_years"):
            params[name] = found.get(name)
    return params


def _free_code(draft: list[Criterion], wanted: str | None) -> str:
    taken = {c.code for c in draft}
    if wanted and wanted not in taken:
        return wanted
    number = 1
    while f"R{number}" in taken:
        number += 1
    return f"R{number}"


def add_suggestion(
    tender: Tender, draft: list[Criterion], job: Job, s: dict[str, Any]
) -> tuple[Criterion, bool]:
    """The criterion for one suggestion and whether it is new. A check that is already on the
    checklist gets the tender's figures instead of a second entry."""
    kind = s["kind"]
    clause = {
        "document_id": s["document_id"],
        "page": s["page"],
        "reference": s["filename"][:200],
    }
    same = WORKS if kind in WORKS else (kind,)
    existing = next((c for c in draft if c.check in same), None)
    if existing is not None and existing.check is not None and kind != "other":
        params = _merged(existing.check, existing.params, s["params"])
        if validate_params(existing.check, params):
            params = existing.params  # the legacy check needs figures this tender lacks
        standard = (existing.nit_evidence or {}).get("from_template")
        if standard is None:
            standard = [n for n, v in existing.params.items() if v is not None]
            standard = standard if existing.needs_verification else []
        left = [n for n in standard if n not in s["params"] and params.get(n) is not None]
        existing.params = params
        existing.nit_evidence = _evidence(job, s, left)
        existing.clause = clause
        existing.source = "nit_ai"
        existing.needs_verification = bool(left)
        return existing, False

    starter = next((item for item in STARTERS if item.check == kind), None)
    template = load_template(tender.work_category)
    item = next((c for c in template.criteria if c.check == kind), None) if template else None
    check: str | None
    if kind == "maximum_turnover":
        check = kind
        evidence = ["turnover_ca_certificate"]
        title = s["title"]
    elif kind != "other":
        check = kind
        evidence = list(starter.evidence if starter else item.evidence if item else [])
        title = starter.title if starter else item.title if item else s["title"]
    else:
        check = "required_documents" if s["document_type"] else None
        evidence = [s["document_type"]] if s["document_type"] else []
        title = s["title"]
        if s.get("conditional") and "if applicable" not in title.lower():
            # A bidder it does not apply to must not fail it (app/criteria/verification.py)
            title = f"{title[:480]}{IF_APPLICABLE}"
    criterion = Criterion(
        id=uuid.uuid4(),
        tender_id=tender.id,
        code=_free_code(draft, starter.code if starter else None),
        title=title[:500],
        check=check,
        method=CriterionMethod.RULE if check else CriterionMethod.MANUAL,
        params=dict(s["params"]),
        evidence_doc_types=evidence,
        source="nit_ai",
        mandatory=True,
        needs_verification=False,
        sort_order=max((c.sort_order for c in draft), default=0) + 1,
        clause=clause,
        nit_evidence=_evidence(job, s, []),
    )
    return criterion, True


def add_to_draft(
    session: AsyncSession,
    tender: Tender,
    draft: list[Criterion],
    job: Job,
    s: dict[str, Any],
    officer: User | None,
) -> None:
    """Put one suggestion on the draft checklist. `officer` is None if the system ticked it."""
    before = {c.id: snapshot(c) for c in draft}
    criterion, new = add_suggestion(tender, draft, job, s)
    if new:
        session.add(criterion)
        draft.append(criterion)
    record_audit(
        session,
        action="criterion.created" if new else "criterion.updated",
        entity_type="criterion",
        entity_id=criterion.id,
        actor=officer,
        before=before.get(criterion.id),
        after={
            **snapshot(criterion),
            "suggested_by": "ai",
            "ticked_by": "officer" if officer else "system",
        },
    )


def add_clear(
    session: AsyncSession,
    tender: Tender,
    draft: list[Criterion],
    job: Job,
    reading: dict[str, Any],
) -> list[str]:
    """Tick every clear suggestion. The keys that were added; the caller saves them with the
    reading ("auto_added"), so one the officer removes afterwards does not come back."""
    keys = []
    for s in reading.get("suggestions") or []:
        if not s.get("listed", True) or not s["quote_checked"]:
            continue
        if NOT_IN_FILES.search(s["title"]):  # only the portal can show it: the officer may add it
            continue
        if ALL_PAPERS.search(s["title"]):  # each of those papers has its own line already
            continue
        if is_added(job, s, draft) or is_unclear(s, reading, draft):
            continue
        add_to_draft(session, tender, draft, job, s, None)
        keys.append(s["key"])
    return keys


async def tick_clear(session: AsyncSession, tender: Tender) -> bool:
    """Tick the clear suggestions of a finished reading, once. Not after the checklist was
    confirmed: a change then means verifying every bidder again, so the officer decides.
    True if something was saved in the session; the caller commits."""
    job = await latest_job(session, tender)
    if job is None:
        return False
    await lock_tender(session, tender)
    await session.refresh(job)  # the worker may have finished it, or ticked them, meanwhile
    if job.status is not JobStatus.SUCCEEDED or not job.result or "auto_added" in job.result:
        return False
    draft = await draft_criteria(session, tender)
    if not draft or await active_checklist(session, tender.id) is not None:
        return False
    if not await is_current(session, tender, job):
        return False
    await _drop_not_asked(session, tender, draft, job.result)
    job.result = {**job.result, "auto_added": add_clear(session, tender, draft, job, job.result)}
    return True


async def _drop_not_asked(
    session: AsyncSession, tender: Tender, draft: list[Criterion], reading: dict[str, Any]
) -> None:
    """A draft made before the papers were read has the department's standard checks. Those
    the tender does not ask for go, unless the notice or a person filled them in."""
    extra = not_asked(reading)
    for c in [c for c in draft if c.check in extra and c.source == "template"]:
        record_audit(
            session,
            action="criterion.deleted",
            entity_type="criterion",
            entity_id=c.id,
            actor=None,
            before={**snapshot(c), "removed_by": "system: the tender does not ask for it"},
        )
        draft.remove(c)
        await session.delete(c)
