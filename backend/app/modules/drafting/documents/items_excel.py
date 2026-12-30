"""Schedule B from the officer's own estimate in Excel (.xls or .xlsx). No AI: the columns are
found by their headings (Description, Quantity, Unit, Rate, Amount).

What is read only fills the form's table: the officer checks it and saves it like typed rows,
so the usual checks and sums (items.py) still decide. Nothing is guessed. A row that is not
clear is taken with an empty box, or left out, and always named in the notes. The file is not
stored.
"""

import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.modules.drafting.documents.items import COLUMNS, MAX_ITEMS
from app.modules.pricing.boq_sheet import BoqError, sheets_of

HEADER_SEARCH = 80  # the headings are near the top
HEADER_DEPTH = 3  # and run over at most 3 rows
MAX_HEADING = 120  # characters; a longer cell is a text, not a heading
SHOWN = 160  # characters of a row quoted in a note

_LIMITS = {c["name"]: c["max_length"] for c in COLUMNS if c.get("max_length")}
_DESC = re.compile(r"description|particular")
_DESC_ITEM = re.compile(r"\bitems?\b(?!\s*\.?\s*(no|number|code|sr))")  # "Items", not "Item No."
_QTY = re.compile(r"quantity|\bqty\b")
_UNIT = re.compile(r"\bunits?\b|\buom\b")
_RATE = re.compile(r"\brates?\b")
_AMOUNT = re.compile(r"\bamount\b")
_WORDS = re.compile(r"\bwords?\b")
_NOT_AMOUNT = re.compile(r"\bwords?\b|\bgst\b|\btax\b")
_SPEC = re.compile(r"\bspec(ification)?s?\.?\s*(code|no)\b")
_TOTAL = re.compile(r"\s*(sub|grand)?[\s-]*total\b", re.I)
# A second row of headings has one of these; "Part A: wiring" under the headings has not
_SUB_HEADING = re.compile(
    r"figure|\bwords?\b|\brs\b|rupees|quantity|\bqty\b|\bunits?\b|\brates?\b|amount"
)
_QTY_UNIT = re.compile(r"([\d,]*\.?\d+)\s*([A-Za-z][A-Za-z. ]*)")

# Word and Excel put these in by themselves; the documents are printed without them.
_PLAIN = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',  # curly quotes
    "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-", "\u2212": "-",  # dashes, minus
    "\u2022": "-", "\u2026": "...", "\u20b9": "Rs.",  # bullet, dots, rupee sign
    "\u2264": "<=", "\u2265": ">=", "\u2126": "ohm", "\u03a9": "ohm", "\u03bc": "\u00b5",
    "\u200b": "", "\u200c": "", "\u200d": "", "\ufeff": "",  # invisible
})  # fmt: skip


class ItemsFileError(ValueError):
    """The file can't be used. The message is shown to the officer."""


@dataclass(frozen=True)
class Note:
    """Something the officer must look at. kind: left_out | no_description | no_quantity |
    no_unit | no_rate | too_long | letters | amount_differs | other_tables"""

    kind: str
    item: int | None  # the row in the form's table; None: not taken
    text: str


@dataclass
class ItemsFile:
    rows: list[dict[str, str | None]] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    total: Decimal = Decimal("0")  # quantity x rate of the rows taken
    file_total: Decimal | None = None  # the total printed in the file, if there is one


def _number(text: str) -> Decimal | None:
    text = re.sub(r"^(rs\.?|\u20b9)\s*|\s*/-$", "", text.strip(), flags=re.I).replace(",", "")
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and abs(value) < Decimal("1e12") else None


def _get(row: list[str], at: int | None) -> str:
    return row[at].strip() if at is not None and at < len(row) else ""


def _plain(number: Decimal, places: int) -> str:
    """Excel keeps 100.8 as 100.80000000000001: rounded to the decimals the form takes."""
    rounded = number.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return f"{rounded.normalize():f}"


def _headings(rows: list[list[str]], at: int) -> tuple[list[str], int]:
    """The heading of every column, and how many rows the headings take."""
    block = [rows[at]]
    for row in rows[at + 1 : at + HEADER_DEPTH]:
        cells = [c for c in row if c]
        if not cells or any(_number(c) is not None or len(c) > MAX_HEADING for c in cells):
            break
        if not any(_SUB_HEADING.search(c.lower()) for c in cells):
            break
        block.append(row)
    width = max(len(r) for r in block)
    names = [" ".join(_get(r, i) for r in block) for i in range(width)]
    return [n.lower() if len(n) <= MAX_HEADING * 2 else "" for n in names], len(block)


def _columns(names: list[str]) -> dict[str, int] | None:
    """Which column is which; None if this is not a table of priced items."""
    out: dict[str, int] = {}

    def take(key: str, *wanted: re.Pattern[str], never: re.Pattern[str] | None = None) -> None:
        for pattern in wanted:
            for i, name in enumerate(names):
                if i in out.values() or not pattern.search(name):
                    continue
                if never is None or not never.search(name):
                    out[key] = i
                    return

    take("spec_code", _SPEC)
    take("quantity", _QTY)
    # The estimate's own rate; in the portal's BOQ other rates are for the bidder to fill
    take("rate", re.compile(r"estimated.*\brate|\brate.*figure"), _RATE, never=_WORDS)
    take("unit", _UNIT, never=re.compile(r"\brate|amount"))
    take("description", _DESC, _DESC_ITEM)
    take("amount", _AMOUNT, never=_NOT_AMOUNT)
    return out if {"description", "quantity", "rate"} <= out.keys() else None


def _table(rows: list[list[str]]) -> tuple[int, int, dict[str, int]] | None:
    """Where the items start, how many columns have a heading, and which column is which."""
    for at, row in enumerate(rows[:HEADER_SEARCH]):
        cells = [c.lower() for c in row if c and len(c) <= MAX_HEADING]
        quantities = [c for c in cells if _QTY.search(c)]
        names = [c for c in cells if _DESC.search(c) or _DESC_ITEM.search(c)]
        if not quantities or not names or (len(names) == 1 and names == quantities):
            continue  # one cell with both words is a sentence, not two headings
        names, depth = _headings(rows, at)
        if columns := _columns(names):
            width = max(i for i, name in enumerate(names) if name) + 1
            return at + depth, width, columns
    return None


def _printable(text: str) -> bool:
    try:
        text.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


def _read(rows: list[list[str]], start: int, width: int, columns: dict[str, int]) -> ItemsFile:
    out = ItemsFile()
    totals: list[Decimal] = []
    pending: list[Note] = []  # texts since the last item: dropped if no item follows
    for whole_row in rows[start:]:
        row = whole_row[:width]  # the portal's BOQ keeps lists of its own far to the right
        cells = [c for c in row if c]
        if not cells or all(_number(c) is not None for c in cells):
            continue  # empty, or the row "1 2 3 4" under the headings
        description = _get(row, columns["description"]).translate(_PLAIN)
        unit = _get(row, columns.get("unit")).translate(_PLAIN)
        raw_quantity = _get(row, columns["quantity"])
        quantity, rate = _number(raw_quantity), _number(_get(row, columns["rate"]))
        if quantity is None and (both := _QTY_UNIT.fullmatch(raw_quantity)):  # "320 Mtr"
            quantity, unit = _number(both[1]), unit or both[2].strip()
        amount = _number(_get(row, columns.get("amount")))
        if not quantity and not rate:
            if any(_TOTAL.match(c) for c in cells):
                numbers = [v for c in cells if (v := _number(c)) is not None and v > 0]
                totals += [amount] if amount else numbers[-1:]
                continue
            text = description or max(cells, key=len)
            if _number(text) is None:
                note = Note("left_out", None, text[:SHOWN])
                # A line with an amount (GST, for one) counts even after the last item
                (out.notes if amount else pending).append(note)
            continue
        if (not quantity or not rate) and any(_TOTAL.match(c) for c in cells):
            totals += [amount] if amount else []
            continue

        out.notes += pending
        pending = []
        n = len(out.rows) + 1
        if n > MAX_ITEMS:
            raise ItemsFileError(f"The file has more than {MAX_ITEMS} items")
        shown = {
            "description": description,
            "quantity": _plain(quantity, 3) if quantity else "",
            "unit": unit,
            "rate": _plain(rate, 2) if rate else "",
            "spec_code": _get(row, columns.get("spec_code")).translate(_PLAIN),
        }
        out.rows.append({**shown, "spec_code": shown["spec_code"] or None, "specification": None})
        quote = (description or " ".join(cells))[:SHOWN]
        for key in ("description", "quantity", "unit", "rate"):
            if not shown[key]:
                out.notes.append(Note(f"no_{key}", n, quote))
        if any(len(shown[k]) > _LIMITS[k] for k in ("description", "unit", "spec_code")):
            out.notes.append(Note("too_long", n, quote))
        if not all(_printable(v) for v in shown.values()):
            out.notes.append(Note("letters", n, quote))
        if quantity and rate:
            exact = Decimal(shown["quantity"] or 0) * Decimal(shown["rate"] or 0)
            worked_out = exact.quantize(Decimal("0.01"), ROUND_HALF_UP)
            out.total += worked_out
            if amount and abs(amount - worked_out) > 1:  # "per 100 metres", or a typing mistake
                out.notes.append(Note("amount_differs", n, f"{worked_out} / {_plain(amount, 2)}"))
    if totals:
        same = next((t for t in totals if abs(t - out.total) <= 1), None)
        out.file_total = (same or totals[-1]).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return out


def read_items(data: bytes) -> ItemsFile:
    """The first table of priced items in the workbook. Raises ItemsFileError."""
    try:
        sheets = sheets_of(data)
    except BoqError as exc:
        raise ItemsFileError(str(exc)) from None
    found = [_read(rows, *table) for rows in sheets if (table := _table(rows))]
    found = [f for f in found if f.rows]
    if not found:
        raise ItemsFileError(
            "No table of items was found. The sheet needs a heading row with Description, "
            "Quantity, Unit and Rate"
        )
    first = found[0]
    if len(found) > 1:
        first.notes.insert(0, Note("other_tables", None, str(len(found) - 1)))
    return first
