"""The checklist's values from the tender papers' own words, found by code. No AI.

The AI reads the requirements; amounts, dates and percentages are looked for again here by the
fixed wording of PWD tenders, because these mistakes were seen on a real tender:

- an amount printed twice with different figures (earnest money Rs. 1,50,000 and Rs. 81,600):
  the notice's own is filled in, and the officer sees every one with its page,
- percentages that stand on another page than the requirement: 40/50/80% of the cost,
- a turnover limit that is a share of the work's yearly value (cost / days x 365),
- the bid closing taken from the pre-bid meeting's line.

A value a person entered is never changed, and nothing changes after the checklist was
confirmed: the screen then shows what the papers say, and the officer
takes it over or not. Every value keeps its page and words, so it can be checked with one
click.
"""

import asyncio
import re
from collections.abc import Collection, Iterable, Iterator
from datetime import datetime
from decimal import Decimal
from typing import Any

from pypdfium2 import PdfiumError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.pages import page_texts
from app.ai.tender_facts import bid_end, completion_days, plausible_emd
from app.criteria.checks import validate_params
from app.models import Criterion, Document, DocumentStatus, Tender, User
from app.services import requirements
from app.services.audit import record_audit
from app.services.checklists import (
    CLAUSE_PAGES,
    active_checklist,
    lock_tender,
    snapshot,
    source_documents,
)
from app.services.criteria import IST, tender_facts
from app.services.storage import Storage

VERSION = 2  # raise it when the patterns change: the papers are then read again
KEY = "paper_values"  # in tender.details
FIRST = {"corrigendum": 0, "nit": 1, "dtp": 2}  # a corrigendum changes what the notice says
QUOTE = 200
ROUTES = {
    "one": "one_work_percent",
    "two": "two_works_percent",
    "three": "three_works_percent",
}

_NUMBER = r"(\d[\d,]*(?:\s?\.\s?\d{1,2})?)(?![\d,])"
_RS = r"(?:rs\.?|₹|inr)\s*"
_FEE = (
    r"(?:payment of|pay(?:ing)?)\s*" + _RS + _NUMBER + r"[^.]{0,120}?tender fees?",
    r"(?:tender (?:form )?fees?|tender cost|cost of (?:blank )?tender(?: form| document)?)"
    r"[^0-9.]{0,25}?" + _RS + _NUMBER,
    _NUMBER + r"\s*/?\s?-?\s*\(\s*non\s?-?\s?refundable",
)
_EMD = (
    r"earnest money(?: deposit)?(?:\s*\(\s*emd\s*\))?[^0-9.]{0,12}?" + _RS + _NUMBER,
    r"sum of\s*" + _RS + _NUMBER + r"\s*/?-?\s*as (?:and by way of )?earnest money",
    r"\be\.?\s?m\.?\s?d\b\.?(?:\s*of)?[^0-9.]{0,12}?" + _RS + _NUMBER,
)
_NO_EXEMPTION = (
    r"(?:no|not?\s+(?:be\s+)?(?:any\s+)?)\s*exemption[^.]{0,60}(?:earnest money|\bemd\b)",
    r"exemption[^.]{0,60}(?:earnest money|\bemd\b)[^.]{0,40}\bnot\b",
    # "Exemption certificate will not be accepted in lieu of Earnest money"
    r"exemption[^.]{0,60}\b(?:not|never)\b[^.]{0,60}(?:earnest money|\bemd\b|bid security)",
)
_EXEMPTION = (
    r"exempt(?:ion|ed)?[^.]{0,60}(?:earnest money|\bemd\b)",
    r"(?:earnest money|\bemd\b)[^.]{0,60}exempt(?:ion|ed)?",
)
_WORKS = r"\b(one|two|three)\b(?:\s*\(\s*\d\s*\))?\s+similar\b[^%]{0,110}?(\d{1,3}(?:\.\d+)?)\s*%"
_YEARLY = (
    r"(\d[\d,]{5,}(?:\.\d+)?)\s*/?-?\s*/\s*(\d{2,4})\s*(?:days?\s*)?"
    r"(?:=\s*[\d.,]+\s*)?[x\u00d7*]\s*365"
)


class _Page:
    def __init__(self, document: Document, number: int, text: str) -> None:
        self.document, self.number, self.text = document, number, text

    def place(self, words: str) -> dict[str, Any]:
        return {
            "document_id": str(self.document.id),
            "filename": self.document.original_filename,
            "page": self.number,
            "quote": " ".join(words.split())[:QUOTE],
        }


def _amount(raw: str) -> Decimal:
    return Decimal(re.sub(r"[\s,]", "", raw))


def _said(page: _Page, patterns: Iterable[str]) -> Iterator[re.Match[str]]:
    """Every match on the page, in the order it is printed."""
    found = [m for p in patterns for m in re.finditer(p, page.text, re.IGNORECASE)]
    return iter(sorted(found, key=lambda m: m.start()))


def _choices(found: Iterable[tuple[Decimal, _Page, str]]) -> list[dict[str, Any]]:
    """Each different amount once, with every page it is on."""
    choices: dict[float, dict[str, Any]] = {}
    for amount, page, words in found:
        value = float(amount)
        value = int(value) if value == int(value) else value
        choice = choices.setdefault(value, {"value": value, **page.place(words), "pages": []})
        if choice["document_id"] == str(page.document.id) and page.number not in choice["pages"]:
            choice["pages"].append(page.number)
    return list(choices.values())


def _fees(pages: list[_Page]) -> Iterator[tuple[Decimal, _Page, str]]:
    for page in pages:
        for found in _said(page, _FEE):
            amount = _amount(found[1])
            if 50 <= amount <= 100_000:
                yield amount, page, found[0]


def _earnest_money(pages: list[_Page], cost: Decimal) -> Iterator[tuple[Decimal, _Page, str]]:
    figure = ",?".join(format(cost.to_integral_value(), "f"))  # with or without commas
    row = (
        r"(?<![\d,])" + figure + r"(?:\.\d+)?(?:\s*/?-)*\s+(?:" + _RS + r")?" + _NUMBER + r"\s*/?-"
    )
    for page in pages:
        for found in _said(page, (row, *_EMD)):  # the notice's table, then the text
            amount = _amount(found[1])
            if plausible_emd(amount, cost):
                yield amount, page, found[0]


def _first(pages: list[_Page], patterns: Iterable[str]) -> tuple[_Page, re.Match[str]] | None:
    return next(((page, m) for page in pages for m in _said(page, patterns)), None)


def _works(pages: list[_Page]) -> dict[str, Any] | None:
    """The three ways to qualify, if one sentence gives at least two of them and no other
    page gives other percentages."""
    best: dict[str, Any] | None = None
    given: dict[str, float] = {}
    for page in pages:
        found = list(re.finditer(_WORKS, page.text, re.IGNORECASE))
        params: dict[str, float] = {}
        for match in found:
            name, percent = ROUTES[match[1].lower()], float(match[2])
            percent = int(percent) if percent == int(percent) else percent
            if not 0 < percent <= 100 or given.setdefault(name, percent) != percent:
                return None  # two different figures: only the officer can say which is right
            params[name] = percent
        if len(params) >= 2 and (best is None or len(params) > len(best["params"])):
            last = [m for m in found if ROUTES[m[1].lower()] in params][-len(params) :]
            best = {
                "params": params,
                **page.place(page.text[last[0].start() : last[-1].end()]),
            }
    return best


def _yearly(pages: list[_Page], cost: Decimal) -> dict[str, Any] | None:
    """Where the papers calculate the work's yearly value: "26206204 /300 = 87354 x 365"."""
    for page in pages:
        for found in re.finditer(_YEARLY, page.text, re.IGNORECASE):
            if abs(_amount(found[1]) - cost) <= 1:
                return {"days": int(found[2]), **page.place(found[0])}
    return None


def find_values(pages: list[_Page], cost: Decimal) -> dict[str, Any]:
    """What the papers say, ready to be saved (JSON)."""
    found: dict[str, Any] = {
        "tender_fee": _choices(_fees(pages)),
        "earnest_money": _choices(_earnest_money(pages, cost)),
        "works": _works(pages),
        "yearly": _yearly(pages, cost),
    }
    if refused := _first(pages, _NO_EXEMPTION):
        found["exemption"] = {"value": "no", **refused[0].place(refused[1][0])}
    elif allowed := _first(pages, _EXEMPTION):
        found["exemption"] = {"value": "yes", **allowed[0].place(allowed[1][0])}
    for page in pages:
        if "closing" not in found and (end := bid_end(page.text)) and "T" in end[0]:
            found["closing"] = {"value": end[0], **page.place(end[1])}
        if "days" not in found and (period := completion_days(page.text, cost)):
            found["days"] = {"value": period[0], **page.place(period[1])}
    if "days" not in found and found["yearly"]:
        found["days"] = {"value": found["yearly"]["days"], **found["yearly"]}
    return found


def _read(documents: list[tuple[Document, bytes]], cost: Decimal) -> dict[str, Any]:
    pages = []
    for document, data in documents:
        try:
            texts = page_texts(data, 1, CLAUSE_PAGES)
        except PdfiumError:  # damaged: nothing to find
            continue
        pages += [_Page(document, n, " ".join(text.split())) for n, text in texts.items()]
    return find_values(pages, cost)


async def remember_papers(session: AsyncSession, storage: Storage, tender: Tender) -> None:
    """Save what the papers say for the checklist screen, and nothing else: also for a draft
    made before the papers changed, or a checklist that is confirmed."""
    found = await read_papers(session, storage, tender)
    if found.get("stamp") == ((tender.details or {}).get(KEY) or {}).get("stamp"):
        return
    await lock_tender(session, tender)  # someone else may be changing the tender
    tender.details = {**(tender.details or {}), KEY: found}
    await session.commit()


async def read_papers(session: AsyncSession, storage: Storage, tender: Tender) -> dict[str, Any]:
    """The values found in the papers as they are now; read again only when they change."""
    documents = [
        d
        for d in await source_documents(session, tender.id)
        if d.status is DocumentStatus.PROCESSED
    ]
    stamp = {
        "version": VERSION,
        "files": sorted(d.sha256 for d in documents),
        "cost": str(tender.estimated_cost.normalize()),
    }
    saved = (tender.details or {}).get(KEY) or {}
    if saved.get("stamp") == stamp:
        return dict(saved)
    documents.sort(key=lambda d: d.created_at, reverse=True)
    documents.sort(key=lambda d: FIRST.get(d.doc_type or "", 3))
    files = [(d, await asyncio.to_thread(storage.read, d.storage_key)) for d in documents]
    return {**await asyncio.to_thread(_read, files, tender.estimated_cost), "stamp": stamp}


# --- putting them on the draft checklist ---------------------------------------------------


def _standard(c: Criterion) -> list[str]:
    """The values that are only the department's standard: they may be replaced."""
    if not c.needs_verification:
        return []
    named = (c.nit_evidence or {}).get("from_template")
    return list(named) if named is not None else [k for k, v in c.params.items() if v is not None]


def _put(c: Criterion, params: dict[str, Any], place: dict[str, Any] | None) -> None:
    """Fill values in, with the place they were found (None keeps the place it has)."""
    if validate_params(c.check, {**c.params, **params}):
        return
    evidence = dict(c.nit_evidence or {"confidence": None, "quote_checked": True})
    left = [name for name in _standard(c) if name not in params]
    evidence["from_nit"] = list(dict.fromkeys([*(evidence.get("from_nit") or []), *params]))
    evidence["from_template"] = left
    if place is not None:
        evidence |= {key: place[key] for key in ("document_id", "page", "quote")}
        c.clause = {
            "document_id": place["document_id"],
            "page": place["page"],
            "reference": place["filename"][:200],
        }
    c.params = {**c.params, **params}
    c.nit_evidence = evidence
    c.source = "nit_ai"
    c.needs_verification = bool(left)


def _note(c: Criterion, name: str, value: dict[str, Any]) -> None:
    """Something for the officer to see beside the values, with its place in the papers."""
    evidence = c.nit_evidence
    if evidence is None:
        evidence = {
            "confidence": None,
            "quote_checked": True,
            "from_nit": [],
            "from_template": _standard(c),
            **{key: value[key] for key in ("document_id", "page", "quote")},
        }
    c.nit_evidence = {**evidence, name: value}


def _ask(c: Criterion, name: str) -> None:
    """Keep the value, but the officer is asked to check it."""
    evidence = dict(c.nit_evidence or {})
    named = evidence.get("from_template") or []
    evidence["from_template"] = list(dict.fromkeys([*named, name]))
    c.nit_evidence = evidence
    c.needs_verification = True


def _payment(
    c: Criterion, choices: list[dict[str, Any]], guessed: Any, contested: Collection[str]
) -> None:
    """`guessed`: an amount the program itself had put on the tender when it was uploaded."""
    now = c.params.get("required_amount")
    values = [choice["value"] for choice in choices]
    if len(values) == 1 and c.check in contested:
        pass  # the AI saw two amounts and only one was found here: the officer decides
    elif values and now not in values and (now is None or now == guessed):
        _put(c, {"required_amount": values[0]}, choices[0])


def fill_draft(
    draft: list[Criterion],
    found: dict[str, Any],
    guessed_emd: Any,
    contested: Collection[str] = (),
) -> None:
    """`contested`: the payments for which the AI saw two amounts in the papers."""
    for c in draft:
        if c.check == "tender_fee":
            _payment(c, found["tender_fee"], None, contested)
        elif c.check == "earnest_money":
            _payment(c, found["earnest_money"], guessed_emd, contested)
            exemption = found.get("exemption")
            if exemption and c.params.get("exemption_allowed") is None:
                where = None if (c.nit_evidence or {}).get("page") else exemption
                _put(c, {"exemption_allowed": exemption["value"]}, where)
                _note(c, "exemption", exemption)
                if exemption["value"] == "yes":  # often only a form that mentions it
                    _ask(c, "exemption_allowed")
        elif c.check in ("verified_experience", "similar_works") and found["works"]:
            standard = _standard(c)
            names = ROUTES.values()
            if all(c.params.get(n) is None or n in standard for n in names):
                routes = {name: found["works"]["params"].get(name) for name in names}
                _put(c, routes, found["works"])
        elif (
            c.check in ("maximum_turnover", "average_turnover")
            and found["yearly"]
            and c.params.get("percent_of") is None
        ):
            where = None if (c.nit_evidence or {}).get("page") else found["yearly"]
            _put(c, {"percent_of": "yearly_value"}, where)
            _note(c, "yearly", found["yearly"])


def _same_moment(value: Any, moment: datetime | None) -> bool:
    if moment is None or not value:
        return False
    try:
        read = datetime.fromisoformat(str(value) + ("T17:00" if len(str(value)) == 10 else ""))
    except ValueError:
        return False
    return (read if read.tzinfo else read.replace(tzinfo=IST)) == moment


def _correct_tender(tender: Tender, found: dict[str, Any]) -> dict[str, Any]:
    """Correct what the program itself had read wrongly at upload. What a person typed, or
    changed later, stays. Returns the changes for the audit log."""
    details = dict(tender.details or {})
    typed = details.get("typed_by_officer") or {}
    read = dict((details.get("read_from_files") or {}).get("values") or {})
    changed: dict[str, Any] = {}
    closing = found.get("closing")
    if closing and "bid_end" not in typed:
        end = tender.bid_submission_end
        when = datetime.fromisoformat(closing["value"]).replace(tzinfo=IST)
        if (end is None or _same_moment(read.get("bid_end"), end)) and when != end:
            changed["bid_submission_end"] = when.isoformat()
            tender.bid_submission_end = when
            read["bid_end"] = closing["value"]
    emd = [choice["value"] for choice in found["earnest_money"]]
    if emd and "emd" not in typed:
        now = tender.emd_amount
        ours = read.get("emd") is not None and now == Decimal(str(read["emd"]))
        if (now is None or ours) and (now is None or float(now) not in emd):
            changed["emd_amount"] = emd[0]
            tender.emd_amount = Decimal(str(emd[0]))
            read["emd"] = str(emd[0])
    if found.get("days") and tender.completion_months is None:
        months = max(1, round(found["days"]["value"] / 30))
        if months <= 120:
            changed["completion_months"] = tender.completion_months = months
    if "read_from_files" in details:
        details["read_from_files"] = {**details["read_from_files"], "values": read}
    details[KEY] = found
    tender.details = details
    return changed


async def fill_from_papers(
    session: AsyncSession,
    storage: Storage,
    tender: Tender,
    draft: list[Criterion],
    user: User | None,
) -> None:
    """Fill the draft checklist's empty and standard values from the tender papers. The caller
    holds the tender lock and commits. `user` is None if the worker does it."""
    if not draft or await active_checklist(session, tender.id) is not None:
        return
    found = await read_papers(session, storage, tender)
    old = (tender.details or {}).get("read_from_files") or {}
    guess = (old.get("values") or {}).get("emd")
    typed = "emd" in ((tender.details or {}).get("typed_by_officer") or {})
    before = {c.id: snapshot(c) for c in draft}
    job = await requirements.latest_job(session, tender)
    contested = requirements.contested((job.result if job else None) or {})
    fill_draft(draft, found, None if guess is None or typed else float(guess), contested)
    if changed := _correct_tender(tender, found):
        record_audit(
            session,
            action="tender.values_corrected",
            entity_type="tender",
            entity_id=tender.id,
            actor=user,
            after={**changed, "by": "tender papers"},
        )
    for c in draft:
        if snapshot(c) != before[c.id]:
            record_audit(
                session,
                action="criterion.updated",
                entity_type="criterion",
                entity_id=c.id,
                actor=user,
                before=before[c.id],
                after={**snapshot(c), "filled_by": "tender papers"},
            )


def shown(tender: Tender) -> dict[str, Any]:
    """What the checklist screen shows beside the values: what the papers print and where, and
    the yearly value with the completion period it is calculated from (days, or the months
    entered on the tender)."""
    facts = tender_facts(tender)
    found = (tender.details or {}).get(KEY) or {}
    return {
        **{key: found.get(key) for key in ("closing", "works", "yearly", "exemption")},
        "tender_fee": found.get("tender_fee") or [],
        "earnest_money": found.get("earnest_money") or [],
        "days": facts.completion_days,
        "months": facts.completion_months,
        "yearly_value": None if facts.yearly_value is None else float(facts.yearly_value),
    }
