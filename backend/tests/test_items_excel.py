"""Schedule B from an Excel file: finding the columns, and naming everything that is unclear."""

import io
from decimal import Decimal
from typing import Any

import httpx
import pytest
from openpyxl import Workbook
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserRole
from app.modules.drafting.documents.items import parse_items, total
from app.modules.drafting.documents.items_excel import ItemsFile, ItemsFileError, read_items
from app.modules.drafting.documents.template import compose
from tests.helpers import auth, make_department, make_user

HEAD = ["Sr. No.", "Qty.", "ITEMS", "Rate", "Unit", "Amount"]
URL = "/api/v1/tender-drafts/read-items"


def book(*sheets: list[list[Any]]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for rows in sheets:
        sheet = workbook.create_sheet()
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def kinds(found: ItemsFile) -> list[tuple[str, int | None]]:
    return [(n.kind, n.item) for n in found.notes]


def test_a_schedule_b_as_the_division_prints_it() -> None:
    found = read_items(book([
        ["SCHEDULE - B"],
        ["Name of Work : Items of electrical work, quantity as per estimate"],
        HEAD,
        [1, 2, 3, 4, 5, 6],
        [1, 320, "Supplying \u2018FR\u2019 wire \u2013 2.5 sq.mm", 100.80000000000001,
         "Mtr", 32256],
        [2, "1,200", "Point wiring", "Rs. 140/-", "Each", 168000],
        ["", "", "TOTAL", "", "", 200256],
        ["", "", "Executive Engineer"],
    ]))  # fmt: skip
    assert [r["description"] for r in found.rows] == [
        "Supplying 'FR' wire - 2.5 sq.mm", "Point wiring",
    ]  # fmt: skip
    assert [(r["quantity"], r["unit"], r["rate"]) for r in found.rows] == [
        ("320", "Mtr", "100.8"), ("1200", "Each", "140"),
    ]  # fmt: skip
    assert (found.total, found.file_total) == (Decimal("200256.00"), Decimal("200256.00"))
    assert found.notes == []
    items, problem = parse_items(found.rows)  # the form takes them as they are
    assert problem is None and total(items) == found.total


def test_headings_over_two_rows_and_the_rate_in_words() -> None:
    found = read_items(book([
        ["Sr No", "Description of Item", "Quantity", "Rate", "Rate", "Unit", "Amount"],
        ["", "", "", "In Words", "In Figure", "", ""],
        [1, "LED fitting", 10, "Rs five hundred Only", 500, "Each", 5000],
    ]))  # fmt: skip
    assert (found.rows[0]["rate"], found.rows[0]["unit"]) == ("500", "Each")
    assert found.notes == []


def test_what_is_unclear_is_named_and_not_guessed() -> None:
    found = read_items(book([
        HEAD,
        ["A", "", "Part A: wiring"],
        [1, 10, "No rate", None, "Each", None],
        [2, None, "No quantity", 50, "Each", None],
        [3, 5, "No unit", 50, None, 250],
        [4, 200, "Rate for 100 metres", 900, "Mtr", 1800],
        [5, 1, "तार", 10, "Each", 10],
        ["", "", "GST 18%", "", "", 360],
        ["", "", "Grand Total", "", "", 2420],
    ]))  # fmt: skip
    assert len(found.rows) == 5
    assert kinds(found) == [
        ("left_out", None), ("no_rate", 1), ("no_quantity", 2), ("no_unit", 3),
        ("amount_differs", 4), ("letters", 5), ("left_out", None),
    ]  # fmt: skip
    assert found.rows[0]["rate"] == "" and found.rows[1]["quantity"] == ""
    assert found.file_total == Decimal("2420.00") != found.total


def test_long_items_and_more_sheets() -> None:
    long = book([HEAD, [1, 1, "x" * 3200, 10, "Each", 10], [2, 1, "y" * 6001, 10, "Each", 10]],
                [HEAD, [1, 1, "Another", 10, "Each", 10]])  # fmt: skip
    assert kinds(read_items(long)) == [("other_tables", None), ("too_long", 2)]
    assert parse_items(read_items(long).rows[:1])[1] is None  # published items are this long


@pytest.mark.parametrize(
    "data", [b"PK\x03\x04 broken", book([["Name", "Price"], ["Wire", 5]]), book([HEAD])]
)
def test_a_file_without_items(data: bytes) -> None:
    with pytest.raises(ItemsFileError):
        read_items(data)


def test_chandrapur_offers_its_classes() -> None:
    template = compose("chandrapur", "A", "chandrapur", ["ei"])
    assert template is not None
    options = template.field("class_of_contractor").options
    assert options is not None
    assert {"value": "B", "label": "Class B & above"} in options


async def test_the_upload(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    department = await make_department(db_session, "EXCEL")
    await make_user(db_session, "officer@excel.test", UserRole.TENDER_OFFICER, department)
    await make_user(db_session, "evaluator@excel.test", UserRole.EVALUATOR, department)
    officer = await auth(api, "officer@excel.test")
    good = {"file": ("b.xlsx", book([HEAD, [1, 2, "Wire", 5.5, "Mtr", 11]]))}
    answer = await api.post(URL, files=good, headers=officer)
    assert answer.status_code == 200, answer.text
    assert answer.json()["total"] == "11.00" and answer.json()["rows"][0]["rate"] == "5.5"
    pdf = {"file": ("b.xlsx", b"%PDF-1.7")}
    assert (await api.post(URL, files=pdf, headers=officer)).status_code == 415
    assert (await api.post(URL, files=good)).status_code == 401
    other = await auth(api, "evaluator@excel.test")
    assert (await api.post(URL, files=good, headers=other)).status_code == 403
