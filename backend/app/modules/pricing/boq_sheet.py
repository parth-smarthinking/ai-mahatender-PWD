"""Reading a priced BOQ Excel (the bidder's, downloaded from the e-tender portal after
Envelope 2 is opened): its items and the rate quoted for each. No AI: the columns are found
by their headings ("Sl. No.", "Item Description", "Quantity", "Units", "Estimated Rate",
"... Rate ...", "... Amount ...").

The file is read here and thrown away; only the numbers are kept.
"""

import io
import re
import zipfile
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any
from xml.etree import ElementTree

import xlrd

from app.pipelines.boq import MAX_ROWS, MAX_XML

HEADER_SEARCH = 80  # the headings are near the top
HEADER_DEPTH = 3  # a heading can run over up to 3 rows

_SL = re.compile(r"\b(sl|srl|sr|s)\s*\.?\s*nos?\b|serial|^s\.?\s*n\.?$|अ\.?\s*क्र")
_ITEM_NO = re.compile(r"\bitem\s*\.?\s*(nos?|number)\b")  # used when there is no "Sl. No."
_DESC = re.compile(r"description|particular|\bitems?\b")
_QTY = re.compile(r"quantity|\bqty\b")
_UNIT = re.compile(r"\bunits?\b|\buom\b")
_EST = re.compile(r"estimated")
_RATE = re.compile(r"\brates?\b")
_BID_RATE = re.compile(r"bid|quoted|basic|figure|offer")
_AMOUNT = re.compile(r"amount")
_NUMBER = re.compile(r"\d+(\.\d+)*")
_TOTAL = re.compile(r"\s*(sub|grand)?[\s-]*total\b", re.I)


class BoqError(ValueError):
    """The file can't be read as a priced BOQ. The message is shown to the officer."""


@dataclass(frozen=True)
class BoqRow:
    sl: str
    description: str
    qty: Decimal | None  # None = a heading row (no quantity, no rate)
    unit: str
    estimated_rate: Decimal | None
    rate: Decimal | None


# ------------------------------------------------------------------ cells, by position


def _cell(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


def _xls_sheets(data: bytes) -> list[list[list[str]]]:
    book = xlrd.open_workbook(file_contents=data)
    return [
        [[_cell(v) for v in sheet.row_values(i)] for i in range(min(sheet.nrows, MAX_ROWS))]
        for sheet in book.sheets()
    ]


def _column(ref: str) -> int:
    """'C12' -> 2"""
    index = 0
    for char in ref:
        if not char.isalpha():
            break
        index = index * 26 + (ord(char.upper()) - 64)
    return index - 1


def _xlsx_sheets(data: bytes) -> list[list[list[str]]]:
    with zipfile.ZipFile(io.BytesIO(data)) as book:

        def xml(name: str) -> ElementTree.Element:
            if book.getinfo(name).file_size > MAX_XML:
                raise BoqError("The Excel file is too large")
            content = book.read(name)
            if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
                raise BoqError("The Excel file is not valid")
            return ElementTree.fromstring(content)

        names = book.namelist()
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            for item in xml("xl/sharedStrings.xml"):
                shared.append("".join(t.text or "" for t in item.iter() if t.tag.endswith("}t")))
        sheets: list[list[list[str]]] = []
        sheet_names = sorted(
            (n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
            key=lambda n: int(re.sub(r"\D", "", n)),
        )
        for name in sheet_names:
            rows: list[list[str]] = []
            for element in xml(name).iter():
                if not element.tag.endswith("}row"):
                    continue
                if len(rows) >= MAX_ROWS:
                    break
                row: list[str] = []
                for cell in element:
                    if not cell.tag.endswith("}c"):
                        continue
                    at = _column(cell.get("r", "")) if cell.get("r") else len(row)
                    if at < 0 or at > 200:
                        continue
                    row.extend([""] * (at + 1 - len(row)))
                    row[at] = _xlsx_value(cell, shared)
                rows.append(row)
            sheets.append(rows)
        return sheets


def _xlsx_value(cell: ElementTree.Element, shared: list[str]) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        return _cell("".join(e.text or "" for e in cell.iter() if e.tag.endswith("}t")))
    value = next((e.text or "" for e in cell if e.tag.endswith("}v")), "")
    if kind == "s":
        return _cell(shared[int(value)]) if value.isdigit() and int(value) < len(shared) else ""
    if kind in (None, "n"):
        try:
            return _cell(float(value)) if value else ""
        except ValueError:
            return _cell(value)
    return _cell(value)


def sheets_of(data: bytes) -> list[list[list[str]]]:
    try:
        return _xlsx_sheets(data) if data.startswith(b"PK") else _xls_sheets(data)
    except BoqError:
        raise
    except Exception:  # any broken file: one plain message
        raise BoqError("The Excel file could not be opened") from None


# ------------------------------------------------------------------ the BOQ table


def _decimal(text: str) -> Decimal | None:
    text = text.replace(",", "").replace("Rs.", "").replace("₹", "").strip()
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _get(row: list[str], index: int | None) -> str:
    return row[index] if index is not None and index < len(row) else ""


def _find(headings: list[str], pattern: re.Pattern[str], taken: set[int]) -> int | None:
    return next((i for i, h in enumerate(headings) if i not in taken and pattern.search(h)), None)


def _heading_rows(rows: list[list[str]], at: int) -> list[list[str]]:
    """The heading row and the rows under it that continue it (never an item row)."""
    block = [rows[at]]
    for row in rows[at + 1 : at + HEADER_DEPTH]:
        if any(_NUMBER.fullmatch(c) for c in row[:2]) and any(
            c and _decimal(c) is None for c in row
        ):
            break  # an item: the headings have ended
        block.append(row)
    return block


def _columns(rows: list[list[str]], at: int) -> dict[str, int | None] | None:
    block = _heading_rows(rows, at)
    width = max(len(r) for r in block)
    headings = [" ".join(_get(r, i) for r in block).lower() for i in range(width)]
    taken: set[int] = set()
    found: dict[str, int | None] = {}
    serial = _SL if any(_SL.search(h) for h in headings) else _ITEM_NO
    for key, pattern in (
        ("sl", serial),
        ("qty", _QTY),
        ("est", _EST),
        ("unit", _UNIT),
        ("desc", _DESC),
    ):
        index = _find(headings, pattern, taken)
        found[key] = index
        if index is not None:
            taken.add(index)
    rates = [i for i, h in enumerate(headings) if i not in taken and _RATE.search(h)]
    found["rate"] = next((i for i in rates if _BID_RATE.search(headings[i])), None)
    if found["rate"] is None and rates:
        found["rate"] = rates[0]
    if found["sl"] is None or found["desc"] is None or found["qty"] is None:
        return None
    return found


def _header(rows: list[list[str]]) -> tuple[int, dict[str, int | None]] | None:
    for at in range(min(len(rows), HEADER_SEARCH)):
        texts = [c.lower() for c in rows[at]]
        if any(_SL.search(t) or _ITEM_NO.search(t) for t in texts) and any(
            _DESC.search(t) for t in texts
        ):
            columns = _columns(rows, at)
            if columns is not None:
                return at, columns
    return None


def _rows(rows: list[list[str]], at: int, columns: dict[str, int | None]) -> list[BoqRow]:
    items: list[BoqRow] = []
    for row in rows[at + 1 :]:
        sl = _get(row, columns["sl"])
        description = _get(row, columns["desc"])
        # Item rows have words; the row of column numbers under the headings ("1 2 3 4 ...")
        # has none.
        if not description or _decimal(description) is not None:
            continue
        qty = _decimal(_get(row, columns["qty"]))
        if not _NUMBER.fullmatch(sl):
            # "2(a)", "A" or no number at all: an item only if it is priced. Left out, its
            # amount would silently be missing from the bidder's total.
            priced = qty and _decimal(_get(row, columns["rate"])) is not None
            if not priced or _TOTAL.match(description):
                continue
        items.append(
            BoqRow(
                sl=sl[:40],
                description=description[:2000],
                qty=qty if qty else None,
                unit=_get(row, columns["unit"])[:40] if qty else "",
                estimated_rate=_decimal(_get(row, columns["est"])) if qty else None,
                rate=_decimal(_get(row, columns["rate"])) if qty else None,
            )
        )
    return items


def read_priced_boq(data: bytes) -> list[BoqRow]:
    """The BOQ's items, in order, with the bidder's rate for each. Raises BoqError."""
    for rows in sheets_of(data):
        header = _header(rows)
        if header is None:
            continue
        items = _rows(rows, *header)
        if any(item.qty is not None for item in items):
            if header[1]["rate"] is None:
                raise BoqError("No rate column was found in this BOQ")
            return items
    raise BoqError(
        "No BOQ table was found: the file needs a heading row with 'Sl. No.' or 'Item No.', "
        "'Description' and 'Quantity'"
    )
