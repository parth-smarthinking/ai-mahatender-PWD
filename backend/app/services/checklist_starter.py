"""The first draft of a tender's verification checklist.

Values come from, in this order: the tender notice (read by the AI, if it is on), the tender
record, and the department's criteria template. Anything none of them gives stays empty, and
the officer fills it in on the checklist screen.
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Any

from app.ai.extract import SYSTEM_RULES, _content
from app.ai.llm import LLMClient, Text
from app.ai.pages import read_pages
from app.core.config import get_settings
from app.criteria.checks import CHECKS, normalize_class, validate_params
from app.criteria.template import load_template
from app.models import Criterion, CriterionMethod, Document, DocumentStatus, Tender
from app.services.storage import Storage

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Starter:
    code: str
    title: str
    check: str
    evidence: tuple[str, ...]
    template_check: str | None = None  # the template check that has the same parameters


STARTERS = (
    Starter(
        "LICENCE",
        "Electrical contractor licence",
        "licence_valid",
        ("electrical_contractor_licence",),
    ),
    Starter(
        "REG",
        "PWD electrical registration",
        "pwd_registration",
        ("pwd_registration_certificate",),
        "pwd_registration",
    ),
    Starter("FEE", "Tender fee", "tender_fee", ("tender_fee_receipt",)),
    Starter(
        "EMD",
        "Earnest money or exemption",
        "earnest_money",
        ("emd_receipt", "emd_exemption"),
    ),
    Starter(
        "WORK",
        "Similar work experience",
        "verified_experience",
        ("work_completion_certificate",),
        "similar_works",
    ),
)

# Every PWD electrical tender asks for these, other works often do not: once all the tender
# papers were read and none asks for one, it is left off.
ONLY_IF_ASKED = ("licence_valid", "pwd_registration")
READ_WELL = 5  # fewer requirements found than this: the reading says little about the tender
ELECTRICAL = re.compile(
    r"electri|light|illuminat|wiring|generator|\bd\.?g\.? set|transformer|sub-?station|\bsolar|"
    r"\blift\b|elevator|hvac|air.?condition|cctv|fire (?:fighting|alarm)|\bpump|विद्युत",
    re.IGNORECASE,
)


def not_asked(reading: dict[str, Any] | None) -> set[str]:
    """The standard checks that the tender papers, all of them read, do not ask for."""
    suggestions = (reading or {}).get("suggestions") or []
    if not reading or reading.get("unread") or len(suggestions) < READ_WELL:
        return set()
    return {check for check in ONLY_IF_ASKED if all(s["kind"] != check for s in suggestions)}


# (check, parameter) -> what to look for in the notice
NOTICE_VALUES: dict[tuple[str, str], str] = {
    ("pwd_registration", "required_class"): "required PWD registration class, one letter A-D",
    ("tender_fee", "required_amount"): "tender fee (cost of tender form) in rupees",
    ("earnest_money", "required_amount"): "earnest money deposit (EMD) in rupees",
    ("earnest_money", "exemption_allowed"): "'yes' if EMD exemption is allowed, 'no' if not",
    ("verified_experience", "one_work_percent"): "one similar work of at least this % of cost",
    ("verified_experience", "two_works_percent"): "two similar works, each at least this %",
    ("verified_experience", "three_works_percent"): "three similar works, each at least this %",
    ("verified_experience", "similar_work_lookback_years"): "works completed in the last N years",
    ("verified_experience", "similar_work_definition"): "its own wording of 'similar work'",
}


@dataclass(frozen=True)
class Notice:
    document_id: str
    answers: dict[str, dict[str, Any]]


def _key(check: str, param: str) -> str:
    return f"{check}__{param}"


def _schema() -> dict[str, Any]:
    def fact(check: str, param: str) -> dict[str, Any]:
        text = CHECKS[check].params[param] in ("text", "class", "yes_no")
        properties: dict[str, Any] = {
            "value": {"type": ["string" if text else "number", "null"]},
            "page": {"type": ["integer", "null"]},
            "quote": {"type": ["string", "null"]},
            "confidence": {"type": "number"},
        }
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    facts = {_key(check, param): fact(check, param) for check, param in NOTICE_VALUES}
    return {
        "type": "object",
        "properties": facts,
        "required": list(facts),
        "additionalProperties": False,
    }


async def read_notice(
    llm: LLMClient | None, storage: Storage, documents: list[Document]
) -> Notice | None:
    """Ask the AI for the checklist values in the latest tender notice. None if there is no
    notice, the AI is off, or it fails: the officer can always fill the values in."""
    notices = [d for d in documents if d.doc_type == "nit" and d.status is DocumentStatus.PROCESSED]
    if llm is None or not notices:
        return None
    document = max(notices, key=lambda d: d.created_at)
    questions = "\n".join(
        f"- {_key(check, param)}: {hint}" for (check, param), hint in NOTICE_VALUES.items()
    )
    try:
        data = await asyncio.to_thread(storage.read, document.storage_key)
        pages = await asyncio.to_thread(
            read_pages, data, document.content_type, get_settings().ai_max_pages
        )
        if not pages:
            return None
        result = await llm.complete_json(
            system=SYSTEM_RULES,
            content=[
                Text(
                    "This is a tender notice. Report these values (percentages as numbers: "
                    f"50% -> 50):\n{questions}"
                ),
                *_content(pages),
            ],
            schema_name="read_checklist_values",
            schema=_schema(),
        )
    except Exception:  # the checklist must not depend on the AI working
        log.exception("could not read checklist values from document %s", document.id)
        return None
    return Notice(str(document.id), result.data)


# Stated by every notice (its header table). If the full reading missed one, the notice is
# read after all, to fill the gaps: never fewer values than reading the notice gives.
ESSENTIAL = (
    ("pwd_registration", "required_class"),
    ("tender_fee", "required_amount"),
    ("earnest_money", "required_amount"),
)


def is_complete(notice: Notice | None) -> bool:
    return notice is not None and all(_key(*value) in notice.answers for value in ESSENTIAL)


def combined(first: Notice | None, second: Notice | None) -> Notice | None:
    """`first`'s values, and `second`'s where `first` has none; each keeps its own file."""
    if first is None or second is None:
        return first or second
    extra = {
        key: {**answer, "document_id": answer.get("document_id") or second.document_id}
        for key, answer in second.answers.items()
        if key not in first.answers and answer.get("value") is not None
    }
    return Notice(first.document_id, {**first.answers, **extra})


def without_amounts(notice: Notice | None, checks: set[str]) -> Notice | None:
    """The notice without the amounts of these checks: the tender gives two, so the officer
    fills in the right one."""
    if notice is None:
        return None
    unclear = {_key(check, "required_amount") for check in checks}
    return Notice(notice.document_id, {k: v for k, v in notice.answers.items() if k not in unclear})


def notice_from_reading(reading: dict[str, Any]) -> Notice | None:
    """The checklist values from a finished reading of all the tender papers
    (app/jobs/read_requirements.py), so the notice is not read and paid for again. That
    reading asks for the same checks and figures, checks every figure against the page and
    gives each one its page, quote and file. None if it found none of the values."""
    answers: dict[str, dict[str, Any]] = {}
    for s in reading.get("suggestions") or []:
        for name, value in (s.get("params") or {}).items():
            key = _key(str(s.get("kind")), name)
            if (s.get("kind"), name) not in NOTICE_VALUES or value is None or key in answers:
                continue
            answers[key] = {
                "value": value,
                "page": s.get("page"),
                "quote": s.get("quote"),
                # a quote read from a picture could not be compared with the page's words
                "confidence": 0.95 if s.get("quote_checked") else 0.7,
                "document_id": s.get("document_id"),
            }
    if not answers:
        return None
    first = next(iter(answers.values()))
    return Notice(str(first["document_id"]), answers)


def starter_criteria(
    tender: Tender,
    suggestions: dict[str, dict[str, str | int]],
    notice: Notice | None,
    reading: dict[str, Any] | None = None,
) -> list[Criterion]:
    low = get_settings().ai_low_confidence
    template = load_template(tender.work_category)
    standard = {c.check: template.params_for(c) for c in template.criteria} if template else {}
    criteria = []
    left_out = not_asked(reading)
    for position, starter in enumerate(STARTERS, 1):
        if starter.check in left_out:
            continue
        check = CHECKS[starter.check]
        params: dict[str, Any] = dict.fromkeys(check.params)
        from_template = []
        for name, value in standard.get(starter.template_check or "", {}).items():
            if name in params:
                params[name] = value
                from_template.append(name)
        if "similar_work_definition" in from_template and not ELECTRICAL.search(tender.title):
            # The department's standard is electrification: wrong for, say, a car park
            params["similar_work_definition"] = f"works of the same kind as: {tender.title}"[:300]
        if starter.check == "earnest_money" and tender.emd_amount is not None:
            params["required_amount"] = float(tender.emd_amount)

        from_nit: list[str] = []
        seen: dict[str, Any] = {}
        for name in params:
            answer = (notice.answers.get(_key(starter.check, name)) if notice else None) or {}
            value = answer.get("value")
            if value is None or float(answer.get("confidence", 0)) < low:
                continue
            if check.params[name] == "class":
                value = normalize_class(value) or value
            elif check.params[name] == "yes_no":
                value = str(value).strip().lower()
            if validate_params(starter.check, {name: value}):
                continue
            params[name] = value
            from_nit.append(name)
            seen = seen or answer
        from_template = [name for name in from_template if name not in from_nit]
        criteria.append(
            Criterion(
                tender_id=tender.id,
                code=starter.code,
                title=starter.title,
                check=starter.check,
                params=params,
                evidence_doc_types=list(starter.evidence),
                method=CriterionMethod.RULE,
                source="nit_ai" if from_nit else "template",
                sort_order=position,
                mandatory=True,
                # A standard value is only a guess for this tender until the officer agrees.
                needs_verification=bool(from_template),
                clause=suggestions.get(starter.code),
                nit_evidence={
                    "document_id": seen.get("document_id") or notice.document_id,
                    "page": seen.get("page"),
                    "quote": seen.get("quote"),
                    "confidence": seen.get("confidence"),
                    "from_nit": from_nit,
                    "from_template": from_template,
                }
                if notice and from_nit
                else None,
            )
        )
    return criteria
