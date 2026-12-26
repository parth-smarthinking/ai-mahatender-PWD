"""Priced BOQs: reading the Excel, the totals and the ranking L1, L2, ..."""

import io
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, Mock
from uuid import UUID

import httpx
import openpyxl
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.models import Bid, BidStatus, Company, Tender, User, UserRole
from app.modules.identity.dependencies import get_current_user
from app.modules.pricing.boq_sheet import BoqError, read_priced_boq
from app.modules.pricing.sheet import rank, state, take_boq
from tests.helpers import SAMPLE_TENDER

HEAD = ["Sl. No.", "Item Description", "Quantity", "Units", "Estimated Rate", "Bid Rate", "Amount"]


def book(*rows: list[Any], head: list[Any] | None = None) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in (["Name of work: test"], head or HEAD, *rows):
        sheet.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def total_of(data: bytes, price: dict[str, Any] | None = None) -> Decimal:
    return take_boq(price if price is not None else state(None), read_priced_boq(data))[1]


@pytest.mark.parametrize(
    "serial", ["Sl. No.", "Sr.No", "S. No.", "S.N.", "Serial number", "Item No.", "अ.क्र."]
)
def test_the_number_column_may_have_any_usual_heading(serial: str) -> None:
    data = book([1, "Cable", 10, "m", 90, 100, None], head=[serial, *HEAD[1:]])
    assert total_of(data) == Decimal("1000.00")


def test_sl_no_is_preferred_when_there_is_also_an_item_number() -> None:
    head = ["Item No.", "Sl. No.", "Description", "Quantity", "Unit", "Quoted rate"]
    rows = read_priced_boq(book(["SSR-7", 1, "Cable", 10, "m", 5], head=head))
    assert [r.sl for r in rows] == ["1"]


def test_every_priced_item_counts_and_totals_do_not() -> None:
    data = book(
        [1, 2, 3, 4, 5, 6, 7],  # column numbers
        [1, "Wiring", None, None, None, None, None],  # a heading
        ["1(a)", "Light point", 2, "no", 1, 10, 20],
        [None, "Extra for conduit", 3, "m", 1, 10, 30],
        ["2", "Panel", 1, "no", 1, "1,00,000.50", None],
        [None, "Total", 6, None, None, 1, 100050.5],
        [None, "Grand total", None, None, None, None, 100050.5],
    )
    assert total_of(data) == Decimal("100050.50")


def test_the_real_layout_of_the_sample_bids_is_ranked() -> None:
    price, totals = state(None), {}
    for folder in sorted((SAMPLE_TENDER / "bidders").iterdir()):
        for path in (folder / "financial").glob("*.xlsx"):
            totals[folder.name] = total_of(path.read_bytes(), price)
    assert len(totals) >= 3
    ranks = rank(totals)
    assert [r.total for r in ranks] == sorted(totals.values())
    assert ranks[0].label == "L1"


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ([1, "Cable", 10, "m", 90, None, None], "No rate"),
        ([1, "Cable", 10, "m", 90, 0, None], "zero"),
        ([1, "Cable", 10, "m", 90, -5, None], "negative"),
        ([1, "Cable", 10, "m", 90, "NaN", None], "No rate"),
    ],
)
def test_a_boq_without_real_prices_is_refused(row: list[Any], message: str) -> None:
    with pytest.raises(BoqError, match=message):
        total_of(book(row))


def test_another_tenders_boq_is_refused() -> None:
    price = state(None)
    total_of(book([1, "Cable", 10, "m", 90, 100, None]), price)
    with pytest.raises(BoqError, match="does not match"):  # a changed quantity
        total_of(book([1, "Cable", 11, "m", 90, 100, None]), price)
    with pytest.raises(BoqError, match="has 2 items"):
        two = book([1, "Cable", 10, "m", 90, 1, None], [2, "Pole", 1, "no", 9, 1, None])
        total_of(two, price)
    with pytest.raises(BoqError):
        read_priced_boq(b"not an excel file")


def test_equal_prices_share_a_rank() -> None:
    ranks = rank({"a": Decimal(5), "b": Decimal(3), "c": Decimal(3)})
    assert [(r.bid_id, r.label) for r in ranks] == [
        ("b", "L1 (tie)"),
        ("c", "L1 (tie)"),
        ("a", "L2"),
    ]


async def test_price_api_returns_the_saved_ranking(app: FastAPI, client: httpx.AsyncClient) -> None:
    officer = User(id=UUID(int=10), full_name="Test Officer", role=UserRole.ADMIN)
    tender = Tender(id=UUID(int=11), reference_no="PWD/11", title="Test tender", details={})
    rows = [
        (Bid(id=UUID(int=i), status=BidStatus.QUALIFIED), Company(name=f"Bidder {i}"))
        for i in (1, 3, 2)
    ]
    session = AsyncMock(spec=AsyncSession)
    session.get.return_value = tender
    session.scalar.return_value = None  # A legacy tender without a versioned checklist.
    session.execute.return_value = Mock(tuples=Mock(return_value=rows))

    async def test_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = test_session
    app.dependency_overrides[get_current_user] = lambda: officer

    base = f"/api/v1/tenders/{tender.id}/price"
    for (bid, _), rate in zip(rows, (5, 3, 3), strict=True):
        boq = book([1, "Cable", 10, "m", 90, rate, None])
        (
            await client.post(f"{base}/bids/{bid.id}/boq", files={"file": ("quote.xlsx", boq)})
        ).raise_for_status()

    ranked = (await client.post(f"{base}/rank")).raise_for_status().json()["ranking"]
    assert ranked["stale"] is False
    assert [
        (r["bid_id"], r["rank"], r["tie"], r["label"], r["total"]) for r in ranked["order"]
    ] == [
        (str(UUID(int=2)), 1, True, "L1 (tie)", "30.00"),
        (str(UUID(int=3)), 1, True, "L1 (tie)", "30.00"),
        (str(UUID(int=1)), 2, False, "L2", "50.00"),
    ]
    assert (await client.get(base)).raise_for_status().json()["ranking"] == ranked
    assert (await client.post(f"{base}/rank")).status_code == 409

    comparative = (
        await client.post(f"{base}/comparative", json={"office": "Test Office"})
    ).raise_for_status()
    assert comparative.content.startswith(b"PK")
    assert "Comparative-Statement-PWD-11.xlsx" in comparative.headers["content-disposition"]

    reopened = await client.post(f"{base}/reopen", json={"reason": "Review prices"})
    assert reopened.raise_for_status().json()["ranking"] is None
    assert (await client.get(base)).raise_for_status().json()["ranking"] is None
