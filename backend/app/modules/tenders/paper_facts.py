"""Upload tender: what the added files contain, and the tender's details with their page. No AI.

The officer adds the tender's papers without sorting them: the notice, the DTP and the BOQ as
separate files, or all in one PDF (a DTP usually has the notice inside). Two things are found in
their text:

- what each file contains (paper_kinds), so nobody has to sort the files into boxes;
- the tender's reference, name of work, estimated cost, EMD, bid closing and completion period
  (read_paper_facts), each with the file, page and words it was found in.

PWD notices print the figures in a table whose columns come in a fixed order (estimated cost,
earnest money, security deposit, time limit). A PDF often stores those cells in a jumbled order,
so here each page is also read row by row, as a person sees it
(app/pipelines/page_rows.py). What the table does not give is looked for by its label, here and
by the patterns for other offices' wording (tender_facts.py); the first pages are tried before
the rest, because a long
tender document has clauses and forms that only look like its details.

The officer sees every value filled in, so one is kept only if it makes sense (an EMD is a small
share of the cost): an empty field is better than a wrong one. A scanned page has no text and
gives nothing.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.modules.tenders import tender_facts as labelled
from app.modules.tenders.tender_facts import (
    _DATE,
    _ESTIMATE,
    _NUMBER,
    _RS,
    _TIME,
    _clean,
    _moment,
    _months,
)

# "Estimate No. 3104 of 2026-27": this form only right after "Est. No."
_EST_NO = r"est(?:imate)?\.?\s*no\.?\s*[:\-]?\s*"
_YEARLY = r"(\d{1,7}\s+of\s+20\d{2}-\d{2,4})"
_CODE = rf"(?:{_EST_NO}{_YEARLY}|(?:{_EST_NO})?{_ESTIMATE})"
# Words that start the next item after the name of work
_AFTER_NAME = (
    labelled._AFTER_NAME
    + r"|online percentage|est(?:imate)?\.? ?no|name of the bidder|\d{1,2}\) bidder"
)


@dataclass(frozen=True)
class PaperPage:
    """One page of an uploaded paper as text. `rows`: the same page read row by row (tables)."""

    file: str
    number: int | None  # None: an Excel file has no pages
    text: str
    rows: str = ""


Place = tuple[str, int | None]


@dataclass
class PaperFacts(labelled.TenderFacts):
    places: dict[str, Place] = field(default_factory=dict)  # name -> file, page
    # The papers list more than one work (a notice for several tenders): the values are the
    # first one's, and the officer must check them.
    several_works: bool = False


def _amount(raw: str) -> Decimal | None:
    """Rupees as they are typed: 14,000.00 is 14000."""
    value = labelled._amount(raw)
    if value is None or value != value.to_integral_value():
        return value
    return value.quantize(Decimal(1))


def _quote(match: re.Match[str]) -> str:
    return match.group(0).strip()[:200]


# How PWD electrical works are named
_WORK_STARTS = (
    r"providing|supply(?:ing)?|sitc|installation|erect(?:ing|ion)|annual|repairs?|replac\w+|"
    r"construction|electrification|electrical|improvement|renovation|maintenance|shifting"
)

Found = tuple[Any, re.Match[str]]  # a value and where it was

FIRST_PAGES = 12  # the notice and the tender's own details are in the first pages


def _reference(text: str) -> Found | None:
    # The estimate number right after "Name of work", else any "Est. No." in the papers
    named = re.search(r"name of (?:the )?work\s*[:\-]*\s*" + _CODE, text, re.I)
    found = named or re.search(rf"{_EST_NO}(?:{_YEARLY}|{_ESTIMATE})", text, re.I)
    if found:
        number = next(g for g in found.groups() if g)
        return re.sub(r"\s*/\s*", "/", number).upper().replace(" OF ", " of "), found
    # The notice's table can print the number alone, right before the name of work
    bare = re.search(_ESTIMATE + r"\s*[:\-]?\s*(?:" + _WORK_STARTS + r")\b", text, re.I)
    if bare:
        return re.sub(r"\s*/\s*", "/", bare.group(1)).upper(), bare
    notice = re.search(
        r"e?[-\s]?tender notice no\.?\s*[:\-]?\s*(\d{1,4})\s*of\s*(20\d{2}-\d{2,4})", text, re.I
    )
    if notice:
        return f"E-Tender Notice {notice.group(1)} of {notice.group(2)}", notice
    return None


# A table's heading or a sentence about the notice, not a name of work
_NOT_A_NAME = re.compile(
    r"^[^a-z0-9]*(?:estimated|online|sealed|and |to |is |are |as |shall|should|the from)"
    r"|estimated cost|earnest money|tender notice|security deposit|tenders? .{0,40}invited"
    r"|approximate (?:value|cost)|bid security|similar type|(?:^|\s)\d{1,2}\) "
    r"|class of contractor|signature|executive engineer|\bsr\.? ?n ?o\b|\bform no\b",
    re.I,
)


# ... or the next column's amount: "Mumbai 32 13,24,956/-"
_NAME_ENDS = (
    r"(?=\s(?:" + _AFTER_NAME + r"|name of (?:the )?work)\b"
    r"|\s\d[\d,]{4,}(?:\.0+)?\s*(?:/|\s\d)|$)"
)


def _title(text: str) -> Found | None:
    """The name of work after its label, or after the estimate number in the notice's table."""
    patterns = (
        r"name of (?:the )?work\s*[:\-|.]*\s*(?P<name>.{10,600}?)" + _NAME_ENDS,
        _CODE + r"\s*[:\-]?\s*(?P<name>.{10,500}?)" + _NAME_ENDS,
    )
    names: list[Found] = []
    for pattern in patterns:
        for found in re.finditer(pattern, text, re.I):
            name = re.sub(r"^page\s*\(?\d+\)?\s*[:\-]?\s*", "", found.group("name"), flags=re.I)
            name = re.sub(r"^" + _CODE + r"\s*[:\-]?\s*", "", name, flags=re.I)
            name = re.sub(r"\s*\best(?:imate)?\.?\s*no\.?\s*$", "", name, flags=re.I)
            name = name.strip(" .:-|,")
            if len(name) >= 10 and not _NOT_A_NAME.search(name):
                names.append((name, found))
    if not names:
        return None
    best = names[0]
    # "... Nandurbar B-1": the next line's first word stuck to it. Another place without it wins.
    for other in names[1:]:
        extra = len(best[0]) - len(other[0])
        if 0 < extra <= 6 and best[0].casefold().startswith(other[0].casefold()):
            best = other
    return best


_PERIOD = r"(\d{1,4})\s*(?:\(\s*[a-z\s-]+\)\s*)?(?:calendar\s+)?(days?|months?|years?)\b"
_END = r"(?:\.0+)?\s*/?\s*-{0,2}\s*"  # how an amount ends: "14,000/-", "14000.00"
# The notice's table row: estimated cost, earnest money, security deposit, then the period
_ROW = re.compile(
    r"(?<![\d,./])" + _NUMBER + _END + _RS + r"\s*" + _NUMBER + _END
    + r"(?:" + _RS + r"\s*" + _NUMBER + r"(?![\d,])(?!\s*(?:days?|months?|years?)\b)" + _END
    + r")?(?:" + _PERIOD + r")?",
    re.I,
)  # fmt: skip


@dataclass(frozen=True)
class _Row:
    cost: Decimal
    emd: Decimal
    months: int | None
    match: re.Match[str]


_SMALLEST = 100_000  # no e-tender is smaller; keeps deposits and fees from looking like a work


def _table_rows(text: str) -> list[_Row]:
    """The works in the notice's table. A row needs the EMD to fit the cost, and a security
    deposit or a period after it, so other figures next to each other are not taken for one."""
    rows: dict[Decimal, _Row] = {}
    position = 0
    while found := _ROW.search(text, position):
        # From the next number, not after the match: "Mumbai 32 13,24,956/- 13,250/-" is first
        # tried as 32 and 13,24,956.
        position = found.end(1)
        cost, emd = _amount(found.group(1)), _amount(found.group(2))
        if cost is None or emd is None or cost < _SMALLEST or not labelled.plausible_emd(emd, cost):
            continue
        deposit = _amount(found.group(3)) if found.group(3) else None
        count, unit = found.group(4), found.group(5)
        if deposit is None and count is None:
            continue
        if deposit is not None and not emd / 2 <= deposit <= cost / 5:
            continue
        months = _months(int(count), unit) if count else None
        if cost not in rows or (rows[cost].months is None and months):
            rows[cost] = _Row(cost, emd, months, found)
    return list(rows.values())


def _cost(text: str) -> Found | None:
    labels = (
        r"amount put to tender|estimated cost\s*\(?\s*put to tender\s*\)?|"
        r"estimated cost put to tender|cost put to tender|estimated cost of (?:the )?work|"
        r"estimated cost"
    )
    for found in re.finditer(
        r"(?:" + labels + r")\s*[:\-]*\s*" + _RS + r"\s*[:\-]?\s*" + _NUMBER, text, re.I
    ):
        value = _amount(found.group(1))
        if value is not None and value >= 1000:
            return value, found
    total = re.search(r"total in figures\s*\|\s*" + _NUMBER, text, re.I)  # BOQ (NIC format)
    if total and (value := _amount(total.group(1))) is not None and value >= 1000:
        return value, total
    return None


def _emd(text: str, cost: Decimal | None) -> Found | None:
    label = (
        r"(?:earnest|erenest|ernest)\s+money(?:\s+deposit)?(?:\s*\(\s*emd\s*\))?"
        r"|\be\.?\s?m\.?\s?d\b\.?"
    )
    for found in re.finditer(
        r"(?:" + label + r")(?:\s*@\s*[\d.]+\s*%)?[^0-9]{0,15}?" + _NUMBER, text, re.I
    ):
        value = _amount(found.group(1))
        if value is None or text[found.end() :].lstrip().startswith("%"):
            continue
        if labelled.plausible_emd(value, cost):
            return value, found
    return None


def _completion(text: str) -> Found | None:
    labels = (
        r"time limit(?: for completion)?(?: of (?:the )?work)?"
        r"|period of completion|completion period|time for completion"
    )
    found = re.search(r"(?:" + labels + r")\s*[:\-]*\s*" + _PERIOD, text, re.I) or re.search(
        _PERIOD + r"\s*\([^)]{2,30}?(?:days?|months?)\s*\)",
        text,
        re.I,  # "90 Days (Ninety days)"
    )
    months = _months(int(found.group(1)), found.group(2)) if found else None
    return (months, found) if found and months else None


def _bid_end(text: str) -> Found | None:
    one = _DATE + _TIME
    labels = (
        r"last date (?:and time )?(?:for|of) (?:receipt|submission) of (?:online )?bids?"
        r"(?: \(bid due date\))?|"
        r"bid due date|last date of (?:online )?submission|bid submission end(?:s|ing)?(?: date)?|"
        r"online bid submission end(?:s|ing)?"
    )
    submission = r"(?:tender|bid) submission (?:period|date)s?"
    # Start and end side by side: "05.12.2026 @ 10.00 am (to) 12.12.2026 @ 03.00 pm"
    both = one + r"[^0-9]{1,12}" + one
    for pattern in (
        r"(?:" + labels + r")[^0-9]{0,40}" + one,
        submission + r"[^0-9]{0,30}" + both,
        both + r"\s*(?:hrs\.?\s*)?(?:tender|bid) submission\b",  # the label printed a line lower
    ):
        for found in re.finditer(pattern, text, re.I):
            when = _moment(*found.groups()[-6:])
            if when:
                return when, found
    return None


class _Text:
    """All pages as one text, remembering which file and page each part came from."""

    def __init__(self, pages: list[PaperPage]) -> None:
        self.parts: list[tuple[int, PaperPage]] = []
        text = ""
        # Row by row first: there the notice's table reads as it is printed
        for page, words in [*((p, p.rows) for p in pages), *((p, p.text) for p in pages)]:
            if clean := _clean(words):
                self.parts.append((len(text), page))
                text += clean + " "
        self.text = text

    def place(self, position: int) -> Place:
        page = next(page for start, page in reversed(self.parts) if start <= position)
        return page.file, page.number

    def find(self, words: str) -> Place | None:
        """Where these words are, whatever their spaces ("a ... b": the last piece counts)."""
        wanted = _letters(words.split(" ... ")[-1])[:60]
        if len(wanted) < 4:
            return None
        for _, page in self.parts:
            if wanted in _letters(page.text) or wanted in _letters(page.rows):
                return page.file, page.number
        return None


def _letters(text: str) -> str:
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def read_paper_facts(pages: list[PaperPage]) -> PaperFacts:
    """The tender's details from the pages of its papers (notice first, then DTP, then BOQ)."""
    facts = PaperFacts()

    def keep(name: str, found: Found | None, source: _Text) -> None:
        if found is not None and name not in facts.values:
            value, match = found
            facts.values[name] = str(value) if isinstance(value, Decimal) else value  # JSON-safe
            facts.quotes[name] = _quote(match)
            facts.places[name] = source.place(match.start())

    def cost() -> Decimal | None:
        known = facts.values.get("estimated_cost")
        return Decimal(known) if known else None

    whole = _Text(pages)
    rows = _table_rows(whole.text)
    facts.several_works = len(rows) > 1
    if rows:
        row = rows[0]
        keep("estimated_cost", (row.cost, row.match), whole)
        keep("emd", (row.emd, row.match), whole)
        keep("completion_months", (row.months, row.match) if row.months else None, whole)

    def by_label(some: list[PaperPage]) -> None:
        text = _Text(some)
        # In rows, a name of work is mixed with the columns beside it: names come from plain text
        plain = _Text([PaperPage(p.file, p.number, p.text) for p in some])
        keep("reference_no", _reference(plain.text), plain)
        keep("title", _title(plain.text), plain)
        keep("title", _title(text.text), text)
        keep("estimated_cost", _cost(text.text), text)
        keep("emd", _emd(text.text, cost()), text)
        keep("bid_end", _bid_end(text.text), text)
        keep("completion_months", _completion(text.text), text)

    first = [p for p in pages if p.number is None or p.number <= FIRST_PAGES]
    by_label(first)
    _add_other_wordings(facts, first)
    if len(first) < len(pages):
        by_label(pages)
    return facts


def _add_other_wordings(facts: PaperFacts, pages: list[PaperPage]) -> None:
    """What the patterns for other offices' papers find, where nothing was found yet."""
    boq = " ".join(p.text for p in pages if p.number is None)
    other = labelled.read_tender_facts([p.text for p in pages if p.number is not None], boq)
    known = facts.values.get("estimated_cost")
    if known and other.values.get("estimated_cost"):
        same = Decimal(known) == Decimal(other.values["estimated_cost"])
        if not same:  # its EMD and period belong to another figure
            other.values.pop("emd", None)
            other.values.pop("completion_months", None)
    source = _Text(pages)
    for name, value in other.values.items():
        if name in facts.values or (name == "title" and _NOT_A_NAME.search(value)):
            continue
        facts.values[name] = value
        if name in ("estimated_cost", "emd"):
            facts.values[name] = str(_amount(value) or value)
        facts.quotes[name] = other.quotes[name]
        locate(facts, name, source)


def locate(facts: PaperFacts, name: str, source: _Text | list[PaperPage]) -> None:
    """Note the page of a value whose words are known (from other patterns, or the AI)."""
    text = source if isinstance(source, _Text) else _Text(source)
    if place := text.find(facts.quotes.get(name, "")):
        facts.places[name] = place


# --- what a file contains --------------------------------------------------------------------

KINDS = ("notice", "dtp", "boq")
_NOTICE_HEAD = re.compile(
    r"tender notice|notice inviting|invitations? for (?:tenders|bids)|tenders? .{0,80}\binvited",
    re.I,
)
_NOTICE_BODY = re.compile(r"earnest money|bid security", re.I)
_COST = re.compile(r"(?:estimated|approximate) (?:cost|amount|value)|put to\s*tender", re.I)
_DTP_TITLE = re.compile(r"draft tender papers?|detailed tender papers?", re.I)
# Parts every B-1 tender document has; a notice only mentions one or two of them
_DTP_PARTS = tuple(
    re.compile(p, re.I)
    for p in (
        r"conditions? of contract", r"percentage rate tender",
        r"declaration of (?:the )?contractor",
        r"\baffidavit\b", r"integrity pact", r"schedule\W{0,4}b\b", r"bank guarantee",
        r"additional conditions?",
    )
)  # fmt: skip
_DTP_PAGES = 10  # a tender document is long; a notice is a few pages
_BOQ = re.compile(
    r"total in figures|(?:item|percentage)[ -](?:rate|wise)? ?boq|^\W*bills? of quantit", re.I
)
_NAMES = (
    ("notice", re.compile(r"notice|(?<![a-z])nit(?![a-z])|सूचना", re.I)),
    ("dtp", re.compile(r"dtp|tender[ _-]?(?:document|paper)", re.I)),
    ("boq", re.compile(r"boq", re.I)),
)


def is_notice_page(text: str) -> bool:
    return bool(_NOTICE_HEAD.search(text) and _NOTICE_BODY.search(text) and _COST.search(text))


def paper_kinds(filename: str, texts: Sequence[str]) -> list[str]:
    """Which of KINDS a PDF contains, from its pages' text; one PDF can hold all three. If the
    text says nothing (a scan), the file's name decides. Empty: neither says."""
    pages = [_clean(t) for t in texts]
    kinds = set()
    if any(is_notice_page(t) for t in pages):
        kinds.add("notice")
    parts = sum(any(p.search(t) for t in pages) for p in _DTP_PARTS)
    if any(_DTP_TITLE.search(t) for t in pages[:5]) or (len(pages) >= _DTP_PAGES and parts >= 4):
        kinds.add("dtp")
    if any(_BOQ.search(t) for t in pages):
        kinds.add("boq")
    if not kinds:
        kinds = {kind for kind, pattern in _NAMES if pattern.search(filename)}
    return [k for k in KINDS if k in kinds]


def likely_kinds(page_count: int | None) -> list[str]:
    """For a PDF whose text and name say nothing: a few pages are a notice, many a tender
    document, which usually has the notice inside. The officer can change it."""
    if page_count is not None and page_count < _DTP_PAGES:
        return ["notice"]
    return ["notice", "dtp"]
