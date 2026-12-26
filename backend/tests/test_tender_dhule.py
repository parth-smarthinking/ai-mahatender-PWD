"""Dhule B-1 template: the officer types the estimate's items, code draws Schedule B into the
DTP, works out every amount and total, and checks the cost put to tender against it."""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UserRole
from app.modules.drafting.documents.generate import PREVIEW_WATERMARK, generate
from app.modules.drafting.documents.items import (
    parse_items,
    rate_words,
    rounded,
    total,
    total_words,
)
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import load_tender_template
from app.modules.drafting.documents.values import check_values
from app.modules.drafting.documents.xls_fill import has_macros, read_cells
from tests.helpers import auth, make_department, make_user

KEY = "dhule_b1_v1"
TEMPLATE = load_tender_template(KEY)
assert TEMPLATE is not None

ITEMS = [
    {"description": "Supplying and erecting PVC insulated copper cable 2.5 sq.mm",
     "quantity": "320", "unit": "M", "rate": "100.80"},
    {"description": "Supplying and erecting street light control panel 415V",
     "quantity": "3", "unit": "Each", "rate": "23875.95", "spec_code": "SW-SWR/MCB",
     "specification": "MCB shall be of C-curve characteristic, ISI marked as per IS 8828."},
    {"description": "Supplying and erecting 100 W decorative LED luminaire",
     "quantity": "64", "unit": "Each", "rate": "20190"},
]  # fmt: skip
# 32256.00 + 71627.85 + 1292160.00 = 1396043.85 -> 13,96,044
COST = "1396044"

VALUES = {
    "notice_no": "41",
    "financial_year": "2026-27",
    "estimate_no": "3104/2026-27",
    "name_of_work": "Providing and erecting decorative street light poles at the temple "
    "premises, Tal. Shahada, Dist. Nandurbar",
    "completion_months": "4",
    "class_of_contractor": '"A" Class The contractor should have experience of similar work',
    "defect_work": "Decorative street Light",
    "items": ITEMS,
    "estimated_cost": COST,
    "emd": "14000",
    "security_deposit": "28000",
    "sd_initial": "14000",
    "sd_from_bills": "14000",
    "tender_fee": "590",
    "bid_start": "2026-12-05T10:00",
    "bid_end": "2026-12-12T15:00",
    "opening_at": "2026-12-14T15:05",
    "defect_liability_months": "60",
}


def test_item_amounts_and_words_like_the_division_prints_them() -> None:
    items, problem = parse_items(ITEMS)
    assert problem is None
    assert [str(i.amount) for i in items] == ["32256.00", "71627.85", "1292160.00"]
    assert total(items) == Decimal("1396043.85") and rounded(total(items)) == 1396044
    assert rate_words(Decimal("100.80")) == "Rs one hundred And eighty paisa only"
    assert rate_words(Decimal("20190")) == "Rs twenty thousand one hundred ninety Only"
    # the exact words printed under the real Est. 2185 Schedule B
    assert total_words(7190211) == (
        "RUPEES SEVENTY-ONE LAKHS NINETY THOUSAND TWO HUNDRED ELEVEN ONLY"
    )


def test_bad_rows_name_the_row() -> None:
    assert parse_items([])[1] == "Add at least one item"
    assert parse_items([{**ITEMS[0], "quantity": "0"}])[1].startswith("Item 1: quantity")
    assert parse_items([ITEMS[0], {**ITEMS[1], "rate": "12.345"}])[1].startswith("Item 2: rate")
    assert parse_items([{**ITEMS[0], "unit": ""}])[1] == "Item 1: Unit is missing"


def test_cost_must_be_the_schedule_b_total() -> None:
    assert check_values(TEMPLATE, VALUES)[0] == {}
    errors, _ = check_values(TEMPLATE, {**VALUES, "estimated_cost": "1396000"})
    assert errors["estimated_cost"] == "Must equal the Schedule B total, rounded: Rs. 13,96,044"
    errors, _ = check_values(TEMPLATE, {**VALUES, "items": []})
    assert errors["items"] == "Missing"


def test_generate_draws_schedule_b_into_the_dtp() -> None:
    made = generate(TEMPLATE, VALUES, PREVIEW_WATERMARK)
    assert made.ok, [c for c in made.checks if not c["ok"]]
    pages = pdf_text(made.files["dtp"])
    # 59 pages of the blank + Schedule B + one specification page, stated on page 2
    assert len(pages) == 61
    assert "Contains Pages 01 To 61" in pages[1]
    assert "SCHEDULE - B" in pages[56] and "1396043.85" in pages[56]
    assert "Detailed Technical Specifications" in pages[57] and "IS 8828" in pages[57]
    assert "LIST OF PREFERRED MATERIALS" in pages[-1]  # the division's closing pages follow
    text = " ".join(pages)
    for old in ("2185/2026", "Kedareshwar", "7190211", "Rs.72000", "SeventyTwo"):
        assert old not in text
    assert "120 Days" in pages[3] and "05.12.2026@10.00 AM" in pages[3]
    assert "64 Months for Decorative street Light" in pages[23]  # 60 + 4 months

    notice = pdf_text(made.files["notice"])
    assert len(notice) == 1 and "E-TENDER NOTICE No. 41 of 2026-2027" in notice[0]
    assert "1396044.00" in notice[0] and "14000.00" in notice[0]

    boq = made.files["boq"]
    assert has_macros(boq)
    cells = read_cells(boq, [(1, 0), (4, 0), (12, 1), (12, 5)])
    assert cells[(1, 0)] == "BoQ_Ver3.0" and cells[(12, 5)] == 1396044.0
    assert cells[(4, 0)].rstrip().endswith(VALUES["name_of_work"])


@pytest.fixture
async def officer(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, str]:
    dhule = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@dhule.test", UserRole.TENDER_OFFICER, dhule)
    return await auth(api, "officer@dhule.test")


async def test_form_with_items_through_the_api(
    api: httpx.AsyncClient, officer: dict[str, str]
) -> None:
    listed = (await api.get("/api/v1/tender-drafts/templates", headers=officer)).json()
    assert {t["key"] for t in listed} >= {"south_mumbai_b1_v1", KEY}
    dhule = next(t for t in listed if t["key"] == KEY)
    items_field = next(f for f in dhule["fields"] if f["name"] == "items")
    assert items_field["type"] == "items"
    assert [c["name"] for c in items_field["columns"]][:4] == [
        "description", "quantity", "unit", "rate"
    ]  # fmt: skip

    draft = (
        await api.post("/api/v1/tender-drafts", json={"template_key": KEY}, headers=officer)
    ).json()
    base = f"/api/v1/tender-drafts/{draft['id']}"
    for step in dhule["steps"]:
        answers = {n: VALUES[n] for n in step["fields"] if n in VALUES}
        saved = await api.patch(
            f"{base}/fields", json={"values": answers, "revision": draft["revision"]},
            headers=officer,
        )  # fmt: skip
        assert saved.status_code == 200, saved.text
        draft = saved.json()
        assert not set(step["fields"]) & set(draft["errors"]), draft["errors"]
    assert draft["fields"]["items"]["value"][1]["rate"] == "23875.95"
    assert draft["ready_to_generate"]
    version = await api.post(f"{base}/generate", headers=officer)
    assert version.status_code == 201, version.text
    assert all(c["ok"] for c in version.json()["checks"])
    assert sorted(version.json()["previews"]) == ["dtp", "notice"]
