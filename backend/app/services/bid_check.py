"""The AI's comparison of one bidder's files with the whole checklist (kept in `bids.ai_check`).

The answers belong to one checklist version and one set of files. If either changes they are
ignored until the comparison is made again.
"""

import re
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.match import Requirement
from app.criteria.checks import CHECKS, TenderFacts
from app.criteria.money import with_rupees
from app.criteria.rules import BidFacts, DocFacts, rupees
from app.criteria.verification import verify
from app.models import (
    Bid,
    Criterion,
    Document,
    DocumentStatus,
    Job,
    JobStatus,
    ResultStatus,
    TenderChecklist,
)
from app.services.jobs import new_job

KIND = "bid.check"
STUCK_AFTER = timedelta(minutes=30)  # a worker that stopped leaves its job "running"

# Asked of every bidder for information: a standard list, whatever the tender asks for.
INFORMATION = {
    "solvency": "Bank solvency certificate",
    "epf": "EPF (provident fund) registration",
    "esic": "ESIC (employee insurance) registration",
    "labour_licence": "Contract labour licence (a labour department licence to employ contract "
    "labour; an electrical contractor licence is not one)",
    "professional_tax": "Professional tax registration",
    "machinery": "Proof of owning or hiring machinery (RC, invoice, lease)",
}


DETAIL_CHARS = 700  # requirement detail sent to the AI
RULE_CHARS = 300  # the rule's own result, inside the detail
CHECKED_BY_CODE = (
    "Code already passed this with the figures read from the bidder's files: {result}. Check "
    "that the pages show these figures and that nothing else in the requirement fails (another "
    "company, a date, the kind of work). Do not redo the arithmetic"
)


FORMER_NAME = re.compile(
    r"\bname\b.{0,40}?\bchanged from\s+(.{4,90}?)\s+to\s+(.{4,90}?)"
    r"(?=\s+with effect|\s+from the|\s+on\s|\s+dated|[,;.]\s|[,;.]?$)",
    re.IGNORECASE,
)


def former_names(files: list[Document]) -> tuple[tuple[str, str], ...]:
    """(old name, new name) on every certificate of change of name among the pages read."""
    found: dict[tuple[str, str], None] = {}
    for document in files:
        for page in (document.page_notes or {}).get("pages") or []:
            notes = " ".join(str(page.get("notes") or "").split())
            if "registrar of companies" in notes.lower():
                found |= {(m[1], m[2]): None for m in FORMER_NAME.finditer(notes)}
    return tuple(found)


PAN_CARD = re.compile(
    r"^\s*(?:\[[^\]]*\]\s*)?(?:Permanent Account Number(?: \(PAN\))?|PAN) card\b", re.IGNORECASE
)
PAN_NUMBER = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
PAN_NAME = re.compile(r"\bName(?: on (?:the )?card)?: *(.{3,90}?)(?=\. |[;\n]|\.?$)")
NOTED = 0.9  # a page the AI read without difficulty, and copied one PAN from


def pan_cards(files: list[Document], parts: list[Document]) -> list[DocFacts]:
    """PAN cards that were sorted as another kind of paper ("PAN and Aadhaar link"): their page
    was read too, so the number and the name are in its notes."""
    cards = []
    for file in files:
        inside = [p for p in parts if p.part_of == file.id]
        for page in (file.page_notes or {}).get("pages") or []:
            notes, number = str(page.get("notes") or ""), page["page"]
            pans, name = set(PAN_NUMBER.findall(notes)), PAN_NAME.search(notes)
            if not PAN_CARD.match(notes) or "income tax" not in notes.lower():
                continue
            if len(pans) != 1 or name is None or not page.get("readable", True):
                continue
            holder = next(
                (p for p in inside if (p.page_from or 0) <= number <= (p.page_to or 0)), file
            )
            if holder.doc_type == "pan_details":
                continue  # read as a PAN card already
            found = {"pan": pans.pop(), "name": name[1].strip()}
            fields: dict[str, dict[str, Any]] = {
                key: {"value": value, "quote": value, "page": number, "confidence": NOTED}
                for key, value in found.items()
            }
            fields["reviewed_document"] = {"value": True, "page": number, "confidence": 1.0}
            cards.append(
                DocFacts(str(holder.id), holder.original_filename, "pan_details", fields, True)
            )
    return cards


def limits(criterion: Criterion, tender: TenderFacts) -> str:
    """The criterion's limits for this tender in words, e.g. "min average turnover:
    Rs. 67,27,250". Without them the AI sees only the formula ("estimated_cost * percent /
    100"), guesses the percentage and may call a passing bidder not met. Empty if none."""
    check = CHECKS.get(criterion.check or "")
    if check is None:
        return ""
    try:
        values = check.thresholds(criterion.params, tender).values
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return ""  # odd params: the officer sees them; the AI just gets no figures

    def shown(key: str, value: Any) -> str:
        if isinstance(value, Decimal) and key.endswith("_inr"):
            return rupees(value)
        if isinstance(value, date):
            return value.strftime("%d.%m.%Y")
        return str(value)

    parts = [
        f"{key.removesuffix('_inr').replace('_', ' ')}: {shown(key, value)}"
        for key, value in values.items()
        if value is not None
    ]
    if not parts:
        return ""
    heading = f"Limits for this tender (estimated cost {rupees(tender.estimated_cost)}): "
    return with_rupees(heading + ", ".join(parts))


def requirement_for(criterion: Criterion, tender: TenderFacts, passed: str = "") -> Requirement:
    """One checklist criterion as the AI is asked about it in the bid check. The limits, and
    `passed` (the rule's own result when it passed), come right after the description so they
    are never cut off."""
    detail = "; ".join(
        part
        for part in (
            CHECKS[criterion.check].description if criterion.check in CHECKS else "",
            limits(criterion, tender),
            CHECKED_BY_CODE.format(result=with_rupees(passed[:RULE_CHARS])) if passed else "",
            with_rupees(criterion.rule_text or ""),
            with_rupees(str((criterion.nit_evidence or {}).get("quote") or "")),
        )
        if part
    )[:DETAIL_CHARS]
    return Requirement(str(criterion.id), with_rupees(criterion.title), detail)


def requirements_for(
    criteria: list[Criterion], tender: TenderFacts, facts: BidFacts, low_confidence: float
) -> list[Requirement]:
    """The checklist as the AI is asked about it for one bidder. Where the rule already passes
    the bidder, the AI is given the rule's result to check against the pages instead of doing
    the arithmetic again: it slipped there (a passing average read as failing), and a rule's
    pass is the only answer the AI's opinion can change (to UNCLEAR)."""
    requirements = []
    for criterion in criteria:
        passed = ""
        if criterion.check not in (None, "required_documents"):
            outcome = verify(criterion, tender, facts, True, low_confidence)
            passed = outcome.reason if outcome.status is ResultStatus.MET else ""
        requirements.append(requirement_for(criterion, tender, passed))
    return requirements


async def uploads(session: AsyncSession, bid_id: uuid.UUID) -> list[Document]:
    """The files as uploaded; the parts of a merged file are inside them."""
    query = (
        select(Document)
        .where(Document.bid_id == bid_id, Document.part_of.is_(None))
        .order_by(Document.created_at, Document.id)
    )
    return list(await session.scalars(query))


def fingerprint(files: list[Document]) -> list[str]:
    return sorted(f"{d.id}:{d.sha256}" for d in files)


def is_for(bid: Bid, checklist: TenderChecklist | None, files: list[Document]) -> bool:
    check = bid.ai_check or {}
    return (
        checklist is not None
        and check.get("checklist_id") == str(checklist.id)
        and check.get("files") == fingerprint(files)
    )


def all_pages_seen(ai_check: dict[str, Any]) -> bool:
    """Did the AI see every page? A hard-to-read page was still read and noted (the AI was
    told it is hard to read), so only a page it never saw may hold what it did not find.
    A check from before "not_seen" was kept counts every listed page as unseen."""
    if "not_seen" in ai_check:
        return not ai_check["not_seen"]
    return not ai_check.get("unread")


async def answers_for(
    session: AsyncSession, bid: Bid, checklist: TenderChecklist | None
) -> dict[str, Any]:
    """criterion id -> the AI's answer; empty unless it is about these files and checklist."""
    if not (bid.ai_check or {}).get("answers"):
        return {}
    if not is_for(bid, checklist, await uploads(session, bid.id)):
        return {}
    return dict((bid.ai_check or {})["answers"])


async def is_running(session: AsyncSession, bid: Bid) -> bool:
    job_id = (bid.ai_check or {}).get("job")
    if not job_id or (bid.ai_check or {}).get("status") not in ("queued", "reading"):
        return False
    job = await session.get(Job, uuid.UUID(job_id), populate_existing=True)
    return (
        job is not None
        and job.status in (JobStatus.QUEUED, JobStatus.RUNNING)
        and datetime.now(UTC) - job.created_at < STUCK_AFTER
    )


async def start(session: AsyncSession, bid: Bid, checklist: TenderChecklist) -> Job | None:
    """Queue the comparison if these files were not compared with this checklist yet.
    The caller holds the bid's lock, commits, and then enqueues the job."""
    files = await uploads(session, bid.id)
    if not any(d.status is DocumentStatus.PROCESSED for d in files):
        return None
    if is_for(bid, checklist, files):
        done = (bid.ai_check or {}).get("status") == "done"
        if done or await is_running(session, bid):
            return None
    job = new_job(session, KIND, {"bid_id": str(bid.id), "checklist_id": str(checklist.id)})
    bid.ai_check = {
        "status": "queued",
        "job": str(job.id),
        "checklist_id": str(checklist.id),
        "files": fingerprint(files),
    }
    return job
