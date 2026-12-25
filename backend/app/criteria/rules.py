"""Rule checks: decide MET / NOT_MET / UNCLEAR for one criterion of one bid.

Input: the facts the AI read from the bid's documents (step 5) and the criterion's params.
Output: status, a reason in plain words, the numbers used, and the evidence for each fact.

The golden rule of this file: a fact that is missing, unreadable, or read with low
confidence never becomes a guess. `read()` stops the check with UNCLEAR instead, so a bad
scan leads to a clarification request, not to a wrong disqualification.

"Is this similar work?" comes from the AI (app/ai/similar_work.py) when it has judged the
certificate against this tender's definition, with its reason kept as evidence. Without it
(AI off or failed) a keyword rule is used: the work's name mentions electrification.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.criteria.checks import (
    TenderFacts,
    normalize_class,
    share,
    turnover_minimum,
    years_before,
)
from app.models import ResultStatus

SIMILAR_WORK_KEYWORDS = ("electrif",)  # replaced by an AI judgement later
CLASS_ORDER = ["D", "C", "B", "A"]  # A is the highest PWD class
GSTIN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]$")
PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


@dataclass
class DocFacts:
    document_id: str
    filename: str
    doc_type: str | None
    fields: dict[str, dict[str, Any]]  # from document.extracted["fields"]
    read: bool  # False: the AI hasn't read it (AI disabled, failed, or still running)
    # AI's "is this similar work?" answer for work certificates (app/ai/similar_work.py):
    # {similar, confidence, reason, definition, model}. None = not asked.
    similar_work: dict[str, Any] | None = None


@dataclass
class BidFacts:
    company_name: str
    company_pan: str | None
    documents: list[DocFacts]
    # Names the bidder had before, from a certificate of change of name among its papers
    former_names: tuple[str, ...] = ()
    # The name the officer entered, when `company_name` is the one on the bidder's papers instead
    # (see `under_papers_name`). Only the PAN check asks the officer if they are the same firm.
    entered_name: str | None = None

    def of_type(self, doc_type: str) -> list[DocFacts]:
        return [d for d in self.documents if d.doc_type == doc_type]


@dataclass
class Outcome:
    status: ResultStatus
    reason: str
    details: dict[str, Any] = field(default_factory=dict)
    evidence: list[dict[str, Any]] = field(default_factory=list)


class Unclear(Exception):
    """A needed fact is missing or not trustworthy: the officer has to look."""


@dataclass
class Reader:
    """Reads facts and collects the evidence for each one used."""

    low_confidence: float
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def one(self, bid: BidFacts, doc_type: str, label: str) -> DocFacts:
        docs = bid.of_type(doc_type)
        if not docs:
            raise Unclear(f"No {label} found among the bid's documents")
        readable = [d for d in docs if d.read]
        if not readable:
            raise Unclear(f"The {label} has not been read yet; check it by hand")
        # A partner's paper, or another paper sorted here by mistake, must not hide the
        # bidder's own: the one in the bidder's name with the most readable facts counts.
        used = FIELDS_USED.get(doc_type, set())

        def fits(doc: DocFacts) -> tuple[bool, int]:
            owner = doc.fields.get(NAME_FIELDS.get(doc_type, "")) or {}
            sure = owner.get("value") and float(owner.get("confidence", 0)) >= self.low_confidence
            stranger = bool(sure) and other_name(str(owner["value"]), bid, self.low_confidence)
            return not stranger, sum(self.has(doc, name) for name in used)

        return max(readable, key=fits)  # the first of those that fit equally well

    def has(self, doc: DocFacts, name: str) -> bool:
        fact = doc.fields.get(name) or {}
        return (
            fact.get("value") not in (None, "", [], {})
            and float(fact.get("confidence", 0)) >= self.low_confidence
        )

    def value(self, doc: DocFacts, name: str, label: str) -> Any:
        f = doc.fields.get(name)
        if not f:
            raise Unclear(f"{label} not found in {doc.filename}")
        # Low confidence first: an empty value read with low confidence means "there but
        # unreadable" (a blurry scan), which is a different message for the officer than
        # "not in the document".
        if float(f.get("confidence", 0)) < self.low_confidence:
            raise Unclear(f"{label} in {doc.filename} is not clearly readable")
        if f.get("value") in (None, "", [], {}):
            raise Unclear(f"{label} not found in {doc.filename}")
        self.evidence.append(
            {
                "document_id": doc.document_id,
                "filename": doc.filename,
                "field": name,
                "page": f.get("page"),
                "quote": f.get("quote"),
                "confidence": f.get("confidence"),
            }
        )
        return f["value"]

    def date(self, doc: DocFacts, name: str, label: str) -> date:
        raw = self.value(doc, name, label)
        try:
            return date.fromisoformat(str(raw)[:10])
        except ValueError:
            raise Unclear(f"{label} '{raw}' in {doc.filename} is not a full date") from None

    def money(self, doc: DocFacts, name: str, label: str) -> Decimal:
        raw = self.value(doc, name, label)
        try:
            return Decimal(str(raw))
        except InvalidOperation:
            raise Unclear(f"{label} '{raw}' in {doc.filename} is not an amount") from None


def rupees(amount: Decimal) -> str:
    """13454500 -> 'Rs. 1,34,54,500' (Indian digit grouping)."""
    whole = int(amount.quantize(Decimal("1")))
    digits = str(abs(whole))
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return "Rs. " + ",".join([*groups, tail]) if groups else f"Rs. {tail}"


def _need_bid_end(t: TenderFacts) -> date:
    if t.bid_end is None:
        raise Unclear("The tender has no bid end date, so validity can't be checked")
    return t.bid_end


# --- one function per check --------------------------------------------------------------


def _validity(doc_type: str, label: str) -> Callable[..., Outcome]:
    def check(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
        bid_end = _need_bid_end(t)
        valid_upto = r.date(r.one(bid, doc_type, label), "valid_upto", f"{label} validity")
        details = {"valid_upto": valid_upto.isoformat(), "bid_end": bid_end.isoformat()}
        if valid_upto >= bid_end:
            return Outcome(ResultStatus.MET, f"{label} valid up to {valid_upto:%d-%m-%Y}", details)
        return Outcome(
            ResultStatus.NOT_MET,
            f"{label} expired on {valid_upto:%d-%m-%Y}, before the bid end date {bid_end:%d-%m-%Y}",
            details,
        )

    return check


def pwd_registration(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    bid_end = _need_bid_end(t)
    doc = r.one(bid, "pwd_registration_certificate", "PWD registration certificate")
    category = str(r.value(doc, "category", "Registration category"))
    raw_class = str(r.value(doc, "class", "Registration class"))
    klass = normalize_class(raw_class) or raw_class.strip()
    valid_upto = r.date(doc, "valid_upto", "Registration validity")
    required = normalize_class(params.get("required_class") or "A") or "A"
    details = {
        "category": category,
        "class": klass,
        "required_class": required,
        "valid_upto": valid_upto.isoformat(),
    }

    problems = []
    if "electric" not in category.lower():
        problems.append(f"category is '{category}', not Electrical")
    if klass not in CLASS_ORDER:
        raise Unclear(f"Registration class '{klass}' is not one of {', '.join(CLASS_ORDER)}")
    if CLASS_ORDER.index(klass) < CLASS_ORDER.index(required):
        problems.append(f"class {klass} is below the required class {required}")
    if valid_upto < bid_end:
        problems.append(f"registration expired on {valid_upto:%d-%m-%Y}")
    if problems:
        return Outcome(ResultStatus.NOT_MET, "PWD registration: " + "; ".join(problems), details)
    return Outcome(ResultStatus.MET, f"Electrical category, class {klass}, valid", details)


def last_financial_years(bid_end: date, count: int) -> list[str]:
    """Completed Indian financial years (April-March) before the bid end date.
    Bid end 15-12-2026 is in FY 2026-27, so the last three completed are
    2023-24, 2024-25, 2025-26."""
    current_start = bid_end.year if bid_end.month >= 4 else bid_end.year - 1
    starts = range(current_start - count, current_start)
    return [f"{y}-{str(y + 1)[-2:]}" for y in starts]


def _fy_key(raw: str) -> str | None:
    if ended := _year_ended(raw):
        return ended
    m = re.search(r"(\d{4})\D+(\d{2,4})", raw)
    return f"{m.group(1)}-{m.group(2)[-2:]}" if m else None


def _year_ended(raw: str) -> str | None:
    """ "2023-03-31" or "Year ended 31st March 2023" -> "2022-23"."""
    iso = re.search(r"(\d{4})-03-31", raw)
    words = re.search(r"31\D{0,12}mar\w*\D{0,3}(\d{4})", raw, re.IGNORECASE)
    numbers = re.search(r"31[./-]0?3[./-](\d{4})", raw)
    found = iso or words or numbers
    if not found:
        return None
    end = int(found[1])
    return f"{end - 1}-{str(end)[-2:]}"


def _turnover_needed(params: dict[str, Any], t: TenderFacts) -> Decimal:
    minimum = turnover_minimum(params, t)
    if minimum is None:
        raise Unclear("The tender has no completion period, so its yearly value is not known")
    return minimum


def average_turnover(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    bid_end = _need_bid_end(t)
    years = int(params.get("turnover_years", 3))
    doc = r.one(bid, "turnover_ca_certificate", "CA turnover certificate")
    raw = r.value(doc, "turnover_by_fy", "Turnover by financial year")
    if not isinstance(raw, dict):
        raise Unclear("Turnover figures are not a year-by-year list")
    by_year = {
        key: Decimal(str(v)) for k, v in raw.items() if (key := _fy_key(str(k))) and v is not None
    }
    wanted = last_financial_years(bid_end, years)
    if missing := [y for y in wanted if y not in by_year]:
        raise Unclear(f"Turnover for {', '.join(missing)} is not in the CA certificate")

    average = (sum((by_year[y] for y in wanted), Decimal(0)) / years).quantize(Decimal("1"))
    required = _turnover_needed(params, t)
    details = {
        "years": wanted,
        "turnover": {y: str(by_year[y]) for y in wanted},
        "average": str(average),
        "required_min": str(required),
    }
    if average >= required:
        return Outcome(
            ResultStatus.MET, f"Average {rupees(average)} meets {rupees(required)}", details
        )
    return Outcome(
        ResultStatus.NOT_MET,
        f"Average {rupees(average)} is below the required {rupees(required)}",
        details,
    )


def maximum_turnover(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    """The best year counts. Where two certificates disagree about a year, the lower figure is
    used: a wrong digit can then never turn a fail into a pass."""
    bid_end = _need_bid_end(t)
    wanted = set(last_financial_years(bid_end, int(params.get("turnover_years") or 5)))
    required = _turnover_needed(params, t)
    docs = bid.of_type("turnover_ca_certificate")
    if not docs:
        raise Unclear("No CA turnover certificate found among the bid's documents")
    figures: dict[str, list[Decimal]] = {}
    pending: list[str] = []
    for doc in docs:
        try:
            raw = r.value(doc, "turnover_by_fy", "Turnover by financial year")
        except Unclear as exc:
            pending.append(str(exc))
            continue
        for label, value in (raw if isinstance(raw, dict) else {}).items():
            year = _fy_key(str(label)) or _year_ended(str(label))
            if year in wanted and value is not None:
                figures.setdefault(year, []).append(Decimal(str(value)))
    lowest = {year: min(values) for year, values in figures.items()}
    differ = sorted(
        year for year, values in figures.items() if max(values) > min(values) * Decimal("1.05")
    )
    details = {
        "turnover": {year: str(lowest[year]) for year in sorted(lowest)},
        "figures_differ": differ,
        "required_min": str(required),
    }
    if lowest and max(lowest.values()) >= required:
        year, best = max(lowest.items(), key=lambda item: item[1])
        note = f" (certificates differ for {', '.join(differ)}; lower used)" if differ else ""
        return Outcome(
            ResultStatus.MET,
            f"Turnover {rupees(best)} in {year} meets {rupees(required)}{note}",
            details,
        )
    if pending or not lowest or differ:
        reason = "; ".join(pending) or (
            f"Certificates differ for {', '.join(differ)}"
            if differ
            else f"No turnover found for {min(wanted)} to {max(wanted)}"
        )
        return Outcome(ResultStatus.UNCLEAR, reason, details)
    return Outcome(
        ResultStatus.NOT_MET,
        f"Highest turnover {rupees(max(lowest.values()))} is below {rupees(required)}",
        details,
    )


def similar_works(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    bid_end = _need_bid_end(t)
    certificates = bid.of_type("work_completion_certificate")
    if not certificates:
        raise Unclear("No work completion certificate found among the bid's documents")
    window_start = years_before(bid_end, int(params.get("similar_work_lookback_years", 5)))
    one_min = share(t.estimated_cost, params["one_work_percent"])
    two_min = share(t.estimated_cost, params["two_works_percent"])
    three_pct = params.get("three_works_percent")
    three_min = share(t.estimated_cost, three_pct) if three_pct is not None else None

    counted: list[dict[str, Any]] = []
    not_counted: list[str] = []
    unreadable: list[str] = []
    for doc in certificates:
        if not doc.read:
            unreadable.append(f"{doc.filename} (not read yet)")
            continue
        try:
            name = str(r.value(doc, "name_of_work", "Name of work"))
            value = r.money(doc, "completed_value_inr", "Completed value")
            completed = r.date(doc, "completion_date", "Completion date")
        except Unclear as exc:
            unreadable.append(str(exc))
            continue
        if not window_start <= completed <= bid_end:
            not_counted.append(f"{name}: completed {completed:%d-%m-%Y}, outside the window")
            continue

        # Similar work: the AI's judgement for this tender's definition if we have one,
        # otherwise the keyword rule. The arithmetic stays here in code either way.
        judgement = doc.similar_work
        definition = params.get("similar_work_definition")
        if judgement and judgement.get("definition") == definition:
            similar_by, why = "ai", str(judgement.get("reason", ""))
            if float(judgement.get("confidence", 0)) < r.low_confidence:
                unreadable.append(f"AI is unsure whether '{name}' is similar work: {why}")
                continue
            similar = bool(judgement.get("similar"))
        else:
            similar_by, why = "keyword", "the name of work mentions electrification"
            similar = any(k in name.lower() for k in SIMILAR_WORK_KEYWORDS)

        if not similar:
            reason = why if similar_by == "ai" else "keyword rule"
            not_counted.append(f"{name}: not similar work ({reason})")
        else:
            counted.append(
                {
                    "name": name,
                    "value": value,
                    "completed": completed.isoformat(),
                    "similar_by": similar_by,
                    "similar_reason": why,
                }
            )

    values = sorted((w["value"] for w in counted), reverse=True)
    route = None
    if values and values[0] >= one_min:
        route = "one_work"
    elif len(values) >= 2 and values[1] >= two_min:
        route = "two_works"
    elif three_min is not None and len(values) >= 3 and values[2] >= three_min:
        route = "three_works"

    details = {
        "window_start": window_start.isoformat(),
        "thresholds": {
            "one_work": str(one_min),
            "two_works_each": str(two_min),
            "three_works_each": str(three_min) if three_min else None,
        },
        "works": [{**w, "value": str(w["value"])} for w in counted],
        "not_counted": not_counted,
        "unreadable": unreadable,
        "route": route,
    }
    if route:
        summary = ", ".join(f"{w['name']} ({rupees(w['value'])})" for w in counted)
        return Outcome(
            ResultStatus.MET, f"Met by the {route.replace('_', ' ')} route: {summary}", details
        )
    if unreadable:
        return Outcome(
            ResultStatus.UNCLEAR,
            "Similar work can't be confirmed: " + "; ".join(unreadable),
            details,
        )
    return Outcome(
        ResultStatus.NOT_MET,
        "No similar work, or works, reaching the required values in the window",
        details,
    )


def bid_capacity(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    if t.years is None:
        raise Unclear("The tender has no completion period, so N can't be calculated")
    doc = r.one(bid, "bid_capacity_statement", "bid capacity statement")
    a = r.money(doc, "max_turnover_inr", "Maximum annual turnover (A)")
    b = r.money(doc, "total_commitments_inr", "Existing commitments (B)")
    m = Decimal(str(params["M"]))
    n = t.years
    capacity = (m * a * n - b).quantize(Decimal("1"))
    details = {
        "M": str(m),
        "A": str(a),
        "N": str(n.quantize(Decimal("0.0001"))),
        "B": str(b),
        "bid_capacity": str(capacity),
        "required_min": str(t.estimated_cost),
    }
    shown = n.quantize(Decimal("0.0001")).normalize()
    text = f"{m} x {rupees(a)} x {shown} - {rupees(b)} = {rupees(capacity)}"
    if capacity >= t.estimated_cost:
        return Outcome(ResultStatus.MET, f"Bid capacity {text}", details)
    return Outcome(
        ResultStatus.NOT_MET,
        f"Bid capacity {text}, below the estimated cost {rupees(t.estimated_cost)}",
        details,
    )


def _bidder_pan(bid: BidFacts, r: Reader) -> str:
    """The bidder's own PAN. A partner's card in the same file says nothing about the bidder."""
    if bid.company_pan:
        return bid.company_pan
    doc = r.one(bid, "pan_details", "PAN document")
    pan = str(r.value(doc, "pan", "PAN")).replace(" ", "").upper()
    if r.has(doc, "name") and (
        owner := other_name(str(doc.fields["name"]["value"]), bid, r.low_confidence)
    ):
        raise Unclear(
            f"The bidder's own PAN card was not found: the one in {doc.filename} is of '{owner}'"
        )
    return pan


def gst_registration(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    doc = r.one(bid, "gst_registration_certificate", "GST registration certificate")
    gstin = str(r.value(doc, "gstin", "GSTIN")).replace(" ", "").upper()
    if not GSTIN.match(gstin):
        return Outcome(
            ResultStatus.NOT_MET, f"GSTIN '{gstin}' is not a valid GSTIN", {"gstin": gstin}
        )
    pan = _bidder_pan(bid, r)
    details = {"gstin": gstin, "pan_in_gstin": gstin[2:12], "bidder_pan": pan}
    if gstin[2:12] != pan and (owner := other_firm(doc, bid, r.low_confidence)):
        raise Unclear(
            f"The bidder's own GST registration was not found: the one in {doc.filename} is of "
            f"'{owner}'"
        )
    if gstin[2:12] != pan:
        return Outcome(
            ResultStatus.NOT_MET,
            f"The PAN inside GSTIN {gstin} does not match the bidder's PAN {pan}",
            details,
        )
    return Outcome(ResultStatus.MET, f"GSTIN {gstin} is valid and matches PAN {pan}", details)


_NAME_NOISE = {"m", "s", "ms", "the", "pvt", "private", "ltd", "limited", "and", "co"}


# "Ramdev Projects Pvt Ltd (formerly known as Ramdev Infotech Pvt Ltd)": the name before it counts
_FORMERLY = re.compile(
    r"[\s(,\[]*\b(?:formerly|earlier|previously|erstwhile)\b.*$", re.IGNORECASE | re.DOTALL
)


def _name_key(name: str) -> str:
    name = _FORMERLY.sub("", name) or name
    words = re.findall(r"[a-z0-9]+", name.lower())
    return " ".join(w for w in words if w not in _NAME_NOISE)


def _former(bid: BidFacts) -> set[str]:
    return {_name_key(name) for name in bid.former_names} - {""}


def same_firm(name: str, bid: BidFacts, low: float) -> bool:
    """Is this the bidder? A short form the officer typed ("SampleFirm") counts as the full name
    only if the bidder's own PAN and GST pages agree on that full name and on the PAN. Pages of
    a firm whose name begins differently (a partner, a sub-contractor) are not the bidder's own."""
    one, entered = _name_key(name), _name_key(bid.company_name)
    if one == entered or one in _former(bid):
        return True
    short = entered.replace(" ", "")
    if len(short) < 5 or not one.replace(" ", "").startswith(short):
        return False

    def partners(doc: DocFacts) -> bool:
        owner = doc.fields.get(NAME_FIELDS[doc.doc_type or ""]) or {}
        key = _name_key(str(owner.get("value") or "")).replace(" ", "")
        sure = float(owner.get("confidence") or 0) >= low
        return sure and bool(key) and not key.startswith(short)

    def read(kind: str, field_name: str) -> set[str]:
        own = [d for d in bid.of_type(kind) if d.read and not partners(d)]
        facts = [d.fields.get(field_name) or {} for d in own]
        return {
            str(f["value"])
            for f in facts
            if f.get("value") and float(f.get("confidence", 0)) >= low
        }

    numbers = {n.replace(" ", "").upper() for n in read("pan_details", "pan")}
    gstins = {g.replace(" ", "").upper() for g in read("gst_registration_certificate", "gstin")}
    names = {_name_key(n) for n in read("pan_details", "name")}
    names |= {_name_key(n) for n in read("gst_registration_certificate", "legal_name")}
    return names == {one} and len(numbers) == 1 and {g[2:12] for g in gstins} == numbers


# The field that says whose document it is, where another company's is not a pass.
OWNER_FIELDS = {
    "electrical_contractor_licence": "holder_name",
    "pwd_registration_certificate": "contractor_name",
    "gst_registration_certificate": "legal_name",
    "work_completion_certificate": "contractor_name",
}


NAME_FIELDS = {**OWNER_FIELDS, "pan_details": "name"}


def other_firm(doc: DocFacts, bid: BidFacts, low: float) -> str | None:
    """The name on the document if it is clearly not the bidder's, else None. A name that is
    missing, unclear or in Marathi proves nothing either way."""
    fact = doc.fields.get(OWNER_FIELDS.get(doc.doc_type or "", ""))
    if not fact or not fact.get("value") or float(fact.get("confidence", 0)) < low:
        return None
    return other_name(str(fact["value"]), bid, low)


def other_name(name: str, bid: BidFacts, low: float) -> str | None:
    """The name if it is clearly not the bidder's, else None."""
    key, entered = _name_key(name.split(",")[0]), _name_key(bid.company_name)
    if not name.isascii() or not key or not entered or key == entered or key in _former(bid):
        return None
    short = entered.replace(" ", "")
    if len(short) < 5 or not key.replace(" ", "").startswith(short):
        return name
    # The officer typed a short form: the PAN says which full name it stands for.
    facts = [d.fields.get("name") or {} for d in bid.of_type("pan_details") if d.read]
    full = {
        _name_key(str(f["value"]))
        for f in facts
        if f.get("value") and float(f.get("confidence", 0)) >= low
    }
    full = {k for k in full if k.replace(" ", "").startswith(short)}
    return name if full and key not in full else None


def name_on_papers(
    bid: BidFacts, low: float, changes: tuple[tuple[str, str], ...] = ()
) -> str | None:
    """The firm whose bid this is by its identity papers, if the name the officer entered is on
    none of them (a typing mistake, a very short form); else None.

    It takes a PAN card and a GST registration with the same name and the same PAN. A bid often
    holds a civil partner's papers too: then the firm with the electrical contractor licence is
    the bidder, and without a clear licence nobody can say. `changes`: (old name, new name) on
    the certificates of change of name."""

    def sure(doc: DocFacts, name: str) -> str:
        fact = doc.fields.get(name) or {}
        good = doc.read and fact.get("value") and float(fact.get("confidence") or 0) >= low
        return str(fact["value"]) if good else ""

    def owners(*kinds: str) -> set[str]:
        names = [sure(d, NAME_FIELDS[kind]) for kind in kinds for d in bid.of_type(kind)]
        return {_name_key(n.split(",")[0]) for n in names if n.isascii()} - {""}

    entered = _name_key(bid.company_name)
    short = entered.replace(" ", "")
    if any(
        name == entered or (len(short) >= 5 and name.replace(" ", "").startswith(short))
        for name in owners(*NAME_FIELDS)
    ):
        return None  # the entered name is on a paper: the usual checks tell the firms apart

    cards = {
        (_name_key(sure(d, "name")), sure(d, "pan").replace(" ", "").upper())
        for d in bid.of_type("pan_details")
    }
    firms: dict[str, tuple[str, str]] = {}  # name key -> the name as printed, its PAN
    for doc in bid.of_type("gst_registration_certificate"):
        name, gstin = sure(doc, "legal_name"), sure(doc, "gstin").replace(" ", "").upper()
        if name.isascii() and GSTIN.match(gstin) and (_name_key(name), gstin[2:12]) in cards:
            firms[_name_key(name)] = (name, gstin[2:12])

    def own(key: str) -> set[str]:
        return {key} | {_name_key(old) for old, new in changes if _name_key(new) == key}

    holders = owners("electrical_contractor_licence")
    everyone = holders or owners(
        "gst_registration_certificate", "pan_details", "pwd_registration_certificate"
    )
    found = [firm for key, firm in firms.items() if everyone <= own(key)]
    if len(found) != 1:
        return None
    name, number = found[0]
    return None if bid.company_pan and bid.company_pan != number else name


def under_papers_name(
    bid: BidFacts, low: float, changes: tuple[tuple[str, str], ...] = ()
) -> BidFacts:
    """The same facts under the name on the bidder's own papers, if `name_on_papers` is sure of
    it. One wrong letter in the entered name otherwise puts a doubt on every single paper."""
    name = name_on_papers(bid, low, changes)
    if name is None:
        return bid
    found = replace(bid, company_name=name, entered_name=bid.company_name)
    found.former_names = tuple(old for old, new in changes if same_firm(new, found, low))
    return found


def pan(params: dict[str, Any], t: TenderFacts, bid: BidFacts, r: Reader) -> Outcome:
    doc = r.one(bid, "pan_details", "PAN document")
    number = str(r.value(doc, "pan", "PAN")).replace(" ", "").upper()
    name = str(r.value(doc, "name", "Name on PAN"))
    details = {"pan": number, "name_on_pan": name, "bidder": bid.company_name}
    if not PAN.match(number):
        return Outcome(ResultStatus.NOT_MET, f"'{number}' is not a valid PAN", details)
    if bid.company_pan and bid.company_pan != number:
        return Outcome(
            ResultStatus.NOT_MET,
            f"PAN {number} differs from the bidder's registered PAN {bid.company_pan}",
            details,
        )
    if not same_firm(name, bid, r.low_confidence):
        return Outcome(
            ResultStatus.UNCLEAR,
            f"Name on PAN '{name}' differs from the bidder '{bid.company_name}'",
            details,
        )
    if bid.entered_name:
        return Outcome(
            ResultStatus.UNCLEAR,
            f"The bidder was entered as '{bid.entered_name}', but the PAN and GST papers are both "
            f"of '{bid.company_name}' (PAN {number}). Pass this only if they are the same firm: "
            "the other requirements were checked under the name on the papers",
            {**details, "bidder": bid.entered_name},
        )
    return Outcome(ResultStatus.MET, f"PAN {number} in the name of {name}", details)


# Which extracted fields the rules above actually read, per document type. Used by the
# bidder's pre-check to warn only about unreadable details that matter. Keep in step with
# the rules when they change (a test checks every rule's fields are listed).
FIELDS_USED: dict[str, set[str]] = {
    "electrical_contractor_licence": {"valid_upto"},
    "pwd_registration_certificate": {"category", "class", "valid_upto"},
    "supervisor_competency_certificate": {"valid_upto"},
    "gst_registration_certificate": {"gstin"},
    "pan_details": {"pan", "name"},
    "turnover_ca_certificate": {"turnover_by_fy"},
    "work_completion_certificate": {"name_of_work", "completed_value_inr", "completion_date"},
    "bid_capacity_statement": {"max_turnover_inr", "total_commitments_inr"},
}


RULES: dict[str, Callable[[dict[str, Any], TenderFacts, BidFacts, Reader], Outcome]] = {
    "licence_valid": _validity("electrical_contractor_licence", "Electrical contractor licence"),
    "pwd_registration": pwd_registration,
    "average_turnover": average_turnover,
    "maximum_turnover": maximum_turnover,
    "similar_works": similar_works,
    "bid_capacity": bid_capacity,
    "gst_registration": gst_registration,
    "pan": pan,
    "supervisor_certificate": _validity(
        "supervisor_competency_certificate", "Supervisor competency certificate"
    ),
}


def evaluate(
    check: str | None,
    params: dict[str, Any],
    tender: TenderFacts,
    bid: BidFacts,
    low_confidence: float,
) -> Outcome:
    if check is None:
        return Outcome(ResultStatus.UNCLEAR, "Custom criterion: to be judged by the officer")
    rule = RULES.get(check)
    if rule is None:
        return Outcome(ResultStatus.UNCLEAR, f"No rule for check '{check}'")
    reader = Reader(low_confidence)
    try:
        outcome = rule(params, tender, bid, reader)
    except Unclear as exc:
        outcome = Outcome(ResultStatus.UNCLEAR, str(exc))
    outcome.evidence = reader.evidence
    return outcome
