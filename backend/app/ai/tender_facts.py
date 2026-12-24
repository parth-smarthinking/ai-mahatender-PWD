"""Read a tender's own details from its uploaded papers, for "Upload tender". No AI.

The officer uploads the notice, the DTP and/or the BOQ; the new tender's reference, name of
work, estimated cost, EMD, bid closing and completion period are found in their text by fixed
patterns: PWD notices print these under the same labels ("Name of Work :-", "Amount Put to
Tender", "Estimated cost put to Tender", "Earnest money", "Time Limit", "Tender Submission
Period", "Last date and time for receipt of online bids"), or in the notice's table, whose
columns come in a fixed order (estimated cost, earnest money, security deposit, time limit).
Other offices word it differently ("Approximate value of work", "Bid Security") and PDFs lose
spaces ("Put ToTender"): the patterns allow for that, and app/ai/tender_details.py asks the AI
for what is still missing.
The BOQ (NIC format) prints the estimate number and name of work in its heading and the total
in "Total in Figures".

Only text can be read this way: a scanned page (a picture) gives nothing, and the tender is
then made with stand-ins (see api/routes/tenders.py upload_tender). Each value keeps the words
it was found in, so anyone can check it on the tender.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

NOTICE_PAGES = 10  # free to read: the notice and its time schedule are in the first pages
DTP_PAGES = 12

_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_RS = r"(?:rs\.?|₹|inr)?"
# Written as an amount: 7,82,88,775 or 17,64,54,768.00 or 26206204, not a page or a year
_MONEY = r"(?<![\d,.])(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d{6,}(?:\.\d+)?)(?![\d,])"
TABLE_CHARS = 900  # from a column's heading to its cell: other headings and the name of work
_DATE = r"(\d{1,2})\s*[./-]\s*(\d{1,2})\s*[./-]\s*(\d{4})"
_TIME = r"(?:[^0-9]{0,12}?(\d{1,2})\s*[.:]\s*(\d{2})\s*([ap]\.?\s?m\.?)?)?"
# "Est.No.3123/2026-27", "RAESD/OW/5118 /2026-20": an estimate number ends in a year
_ESTIMATE = r"([a-z0-9]+(?:\s?/\s?[a-z0-9]+)*\s?/\s?20\d{2}-\d{2,4})"
_CODE = r"(?:est(?:imate)?\.?\s*no\.?\s*[:\-]?\s*)?" + _ESTIMATE
# Words that start the next item after the name of work
_AFTER_NAME = (
    r"amount put to\s*tender|estimated cost|estimate cost|agreement no|tender no|e-?\s?tender|"
    r"contractor\s+no\.?\s+of|signature of|government of|office of the|page no|check\s?list|"
    r"index\b|period of|sr\.?\s?no|approximate (?:value|cost)|bid security|time and date|"
    r"certified that|accepted tender|agency|time limit|earnest|contract no|bidder name|"
    r"price schedule"
)


@dataclass
class TenderFacts:
    values: dict[str, Any] = field(default_factory=dict)  # name -> value (absent if not found)
    quotes: dict[str, str] = field(default_factory=dict)  # name -> words it was found in
    model: str | None = None  # the AI that added some of them (app/ai/tender_details.py)


def _clean(text: str) -> str:
    text = text.replace("￾", "-").replace("­", "-")
    return re.sub(r"\s+", " ", text).strip()


def _amount(raw: str) -> Decimal | None:
    try:
        value = Decimal(raw.replace(",", "").rstrip("."))
    except InvalidOperation:
        return None
    return value if value > 0 else None


def _quote(text: str, match: re.Match[str]) -> str:
    return text[match.start() : match.end()].strip()[:200]


def _moment(day: str, month: str, year: str, hour: str | None, minute: str | None,
            half: str | None) -> str | None:  # fmt: skip
    try:
        when = datetime(int(year), int(month), int(day))
    except ValueError:
        return None
    if hour is None:
        return when.date().isoformat()
    h, m = int(hour), int(minute or 0)
    if half and half.replace(".", "").replace(" ", "").lower() == "pm" and h < 12:
        h += 12
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return when.date().isoformat()
    return when.replace(hour=h, minute=m).strftime("%Y-%m-%dT%H:%M")


def _reference(text: str) -> tuple[str, str] | None:
    # The estimate number right after "Name of work", else any "Est. No." in the papers
    named = re.search(r"name of (?:the )?work\s*[:\-]*\s*" + _CODE, text, re.I)
    found = named or re.search(r"est(?:imate)?\.?\s*no\.?\s*[:\-]?\s*" + _ESTIMATE, text, re.I)
    if found:
        return re.sub(r"\s*/\s*", "/", found.group(1)).upper(), _quote(text, found)
    notice = re.search(
        r"e[-\s]?tender notice no\.?\s*[:\-]?\s*(\d{1,4})\s*of\s*(20\d{2}-\d{2,4})", text, re.I
    )
    if notice:
        return f"E-Tender Notice {notice.group(1)} of {notice.group(2)}", _quote(text, notice)
    return None


def _title(text: str) -> tuple[str, str] | None:
    found = re.search(
        r"name of (?:the )?work\s*[:\-]*\s*(.{10,600}?)(?=\s(?:" + _AFTER_NAME + r")\b|$)",
        text,
        re.I,
    )
    if not found:
        return None
    name = re.sub(r"^" + _CODE + r"\s*[:\-]?\s*", "", found.group(1), flags=re.I).strip(" .:-")
    return (name, _quote(text, found)) if len(name) >= 10 else None


def _cost(text: str) -> tuple[Decimal, str] | None:
    labels = (
        r"amount put to\s*tender|estimated cost\s*\(?\s*put to\s*tender\s*\)?|"
        r"cost put to\s*tender|estimated cost of (?:the )?work|estimated cost|"
        r"(?:approximate|approx\.?|estimated|probable) (?:value|cost|amount) of (?:the )?"
        r"(?:work|contract)"
    )
    for found in re.finditer(
        r"(?:" + labels + r")\s*[:\-]*\s*" + _RS + r"\s*[:\-]?\s*" + _NUMBER, text, re.I
    ):
        value = _amount(found.group(1))
        if value is not None and value >= 1000:
            return value, _quote(text, found)
    if (cell := _cost_in_table(text)) is not None:
        return cell
    total = re.search(r"total in figures\s*\|\s*" + _NUMBER, text, re.I)  # BOQ (NIC format)
    if total and (value := _amount(total.group(1))) is not None and value >= 1000:
        return value, _quote(text, total)
    return None


def _cost_in_table(text: str) -> tuple[Decimal, str] | None:
    """The cost under a column heading ("Approximate value of work in Rs."): the headings of the
    other columns and the name of work stand in between. A printed total wins ("Electric cost,
    Civil cost, Total cost"), else the first figure that is written as an amount."""
    heading = (
        r"(?:approximate|approx\.?|estimated|probable)\s+(?:value|cost|amount)"
        r"(?:\s+of\s+(?:the\s+)?(?:work|contract))?|cost of (?:the )?work"
    )
    for found in re.finditer(heading, text, re.I):
        after = text[found.end() : found.end() + TABLE_CHARS]
        total = re.search(r"total(?: cost| amount)?\s*[:\-]*\s*" + _RS + r"\s*[:\-]*\s*"
                          + _MONEY, after, re.I)  # fmt: skip
        cell = total or re.search(_MONEY, after)
        value = _amount(cell.group(1)) if cell else None
        if cell and value is not None and value >= 50_000:
            words = f"{found.group(0)} ... {cell.group(0).strip()}"
            return value, words[:200]
    return None


def _after_cost(text: str, cost: Decimal) -> Iterator[re.Match[str]]:
    """The notice's table row: estimated cost, then earnest money, security deposit, period.
    The cost is printed in other places too, so every place is tried; with or without commas."""
    figure = ",?".join(format(cost.to_integral_value(), "f"))
    row = r"(?<![\d,])" + figure + r"(?:\.\d+)?(?:\s*/?-)*\s+(?=(.{0,450}))"
    return re.finditer(row, text)


def plausible_emd(value: Decimal, cost: Decimal | None) -> bool:
    """0.1% to 5% of the cost. "Earnest money. 25. VALIDITY PERIOD" is a clause number."""
    return value >= 100 if cost is None else cost / 1000 <= value <= cost / 20


def _emd(text: str, cost: Decimal | None) -> tuple[Decimal, str] | None:
    label = (
        r"(?:earnest|erenest|ernest)\s+money(?:\s+deposit)?(?:\s*\(\s*emd\s*\))?"
        r"|\be\.?\s?m\.?\s?d\b\.?|bid security"
    )
    for found in re.finditer(
        r"(?:" + label + r")(?:\s*@\s*[\d.]+\s*%)?[^0-9]{0,15}?" + _NUMBER, text, re.I
    ):
        value = _amount(found.group(1))
        if value is not None and plausible_emd(value, cost):
            return value, _quote(text, found)
    for row in _after_cost(text, cost) if cost is not None else ():
        nxt = re.match(r"\s*" + _RS + r"\s*" + _NUMBER, row.group(1), re.I)
        value = _amount(nxt.group(1)) if nxt else None
        if value is not None and plausible_emd(value, cost):
            return value, f"{row.group(0)}{row.group(1)}".strip()[:200]
    return None


def _months(count: int, unit: str) -> int | None:
    unit = unit.lower()
    months = (
        count / 30 if unit.startswith("day") else count * 12 if unit.startswith("year") else count
    )
    whole = max(1, round(months))
    return whole if whole <= 120 else None


def _period(text: str, cost: Decimal | None) -> tuple[int, str, str] | None:
    """The completion period as printed: 300, "Days", and its words."""
    period = r"(\d{1,4})\s*(?:\(\s*[a-z\s-]+\)\s*)?(?:calendar\s+)?(days?|months?|years?)\b"
    labels = (
        r"time limit(?: for completion)?(?: of (?:the )?work)?"
        r"|period of completion|completion period|time for completion"
    )
    found = re.search(r"(?:" + labels + r")\s*[:\-]*\s*" + period, text, re.I)
    if found:
        return int(found.group(1)), found.group(2), _quote(text, found)
    for row in _after_cost(text, cost) if cost is not None else ():
        if inside := re.search(period, row.group(1), re.I):
            words = f"{row.group(0)}{row.group(1)}".strip()[:200]
            return int(inside.group(1)), inside.group(2), words
    return None


def _completion(text: str, cost: Decimal | None) -> tuple[int, str] | None:
    if (found := _period(text, cost)) is None:
        return None
    months = _months(found[0], found[1])
    return (months, found[2]) if months else None


def completion_days(text: str, cost: Decimal | None) -> tuple[int, str] | None:
    """The completion period, if the papers give it in days."""
    found = _period(text, cost)
    if found is None or not found[1].lower().startswith("day") or not 1 <= found[0] <= 3650:
        return None
    return found[0], found[2]


def bid_end(text: str) -> tuple[str, str] | None:
    one = _DATE + _TIME
    labels = (
        r"last date (?:and time )?(?:for|of) (?:receipt|submission) of (?:online )?bids?"
        r"(?: \(bid due date\))?|"
        r"bid due date|last date of (?:online )?submission|bid submission end(?:s|ing)?(?: date)?|"
        r"online bid submission end(?:s|ing)?"
    )
    found = re.search(r"(?:" + labels + r")[^0-9]{0,40}" + one, text, re.I)
    if found:
        when = _moment(*found.groups())
        return (when, _quote(text, found)) if when else None
    # "Tender Submission Period 20/11/2026@10.00 AM 27/11/2026 @03.00 PM": the period's end
    period = re.search(r"(?:tender|bid) submission (?:period|date)s?(.{0,90})", text, re.I)
    if period:
        # Its first two dates. The next line of the schedule is the pre-bid meeting or the
        # opening: "27/11/2026 TO 04/12/2026 @ 05.30PM 3 Pre Bid 30/11/2026"
        moments = list(re.finditer(one, period.group(1), re.I))[:2]
        if moments:
            when = _moment(*moments[-1].groups())
            words = text[period.start() : period.start(1) + moments[-1].end()].strip()[:200]
            return (when, words) if when else None
    return None


def read_tender_facts(texts: list[str], boq_text: str | None) -> TenderFacts:
    """The tender's details from the text of its papers (notice first, then DTP, then BOQ)."""
    text = _clean(" \n ".join([*texts, boq_text or ""]))
    facts = TenderFacts()

    def keep(name: str, found: tuple[Any, str] | None) -> Any:
        if found is not None:
            value, facts.quotes[name] = found
            facts.values[name] = str(value) if isinstance(value, Decimal) else value  # JSON-safe
            return found[0]
        return None

    keep("reference_no", _reference(text))
    keep("title", _title(text))
    cost = keep("estimated_cost", _cost(text))
    keep("emd", _emd(text, cost))
    keep("bid_end", bid_end(text))
    keep("completion_months", _completion(text, cost))
    return facts
