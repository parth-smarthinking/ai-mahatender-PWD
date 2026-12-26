"""The price evaluation list, the figures of the Reports page, and what the price sheet tells
about each rank: right numbers, one page at a time, only the user's own department."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bid, BidStatus, ResultStatus, Tender, TenderStatus, UserRole
from app.modules.dashboard.reports import financial_year
from app.modules.evaluation.validity import technical_revision
from app.modules.pricing.limits import percent_of, unusually_low
from app.modules.pricing.sheet import rank, ranked_entry
from app.modules.tenders.facts import IST
from tests.helpers import auth, make_department, make_user
from tests.test_dashboard import counted, make_tender, paper, result_of

API = "/api/v1/dashboard"
S = BidStatus


@pytest.fixture
async def office(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    mine = await make_department(db_session, "PWD_MINE")
    other = await make_department(db_session, "PWD_OTHER")
    people = {
        "mine": (UserRole.TENDER_OFFICER, mine),
        "evaluator": (UserRole.EVALUATOR, mine),
        "other": (UserRole.TENDER_OFFICER, other),
        "admin": (UserRole.ADMIN, None),
        "bidder": (UserRole.BIDDER, None),
    }
    for name, (role, department) in people.items():
        await make_user(db_session, f"{name}@test.in", role, department)
    await db_session.commit()
    headers = {name: await auth(api, f"{name}@test.in") for name in people}
    return {"mine": mine, "other": other, "headers": headers}


async def get(api: httpx.AsyncClient, office: dict[str, Any], who: str, path: str) -> Any:
    response = await api.get(f"{API}{path}", headers=office["headers"][who])
    assert response.status_code == 200, response.text
    return response.json()


async def price(
    session: AsyncSession,
    tender: Tender,
    totals: dict[Bid, int],
    *,
    ranked: bool = True,
    others: list[Bid] | None = None,
) -> None:
    """Priced BOQs with one item, and the ranking made from them."""
    sums = {str(bid.id): Decimal(total) for bid, total in totals.items()}
    item = {"sl": "1", "description": "Cable", "qty": "10", "unit": "m", "estimated_rate": "100"}
    file = {"file": "boq.xlsx", "sha256": "0" * 64, "by": "Officer", "at": "2026-08-02T06:00:00Z"}
    sheet: dict[str, Any] = {
        "items": [item],
        "bids": {
            bid_id: {**file, "rates": [str(total / 10)], "total": str(total)}
            for bid_id, total in sums.items()
        },
    }
    if ranked:
        sheet["ranked"] = {
            **ranked_entry(rank(sums), "Officer"),
            "at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
            "technical_revision": await technical_revision(
                session, tender, [*totals, *(others or [])]
            ),
        }
    tender.details = {"price": sheet}
    await session.commit()


def test_a_price_against_the_estimate() -> None:
    hundred = Decimal(100)
    assert percent_of(Decimal("87.86"), hundred) == Decimal("-12.1")
    assert percent_of(Decimal("102.3"), hundred) == Decimal("2.3")
    assert percent_of(hundred, Decimal(0)) is None
    ten = Decimal(10)
    assert unusually_low(Decimal("89.99"), hundred, ten)
    assert not unusually_low(Decimal(90), hundred, ten)
    assert not unusually_low(Decimal(1), hundred, None)


def test_the_financial_year_begins_on_the_first_of_april_in_india() -> None:
    assert financial_year(datetime(2026, 3, 31, 23, 59, tzinfo=IST)) == 2025
    assert financial_year(datetime(2026, 3, 31, 18, 30, tzinfo=UTC)) == 2026
    assert financial_year(datetime(2027, 1, 1, tzinfo=IST)) == 2026


async def test_the_price_sheet_tells_rates_and_distances(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    made = await make_tender(db_session, office["mine"], [S.QUALIFIED, S.QUALIFIED, S.SUBMITTED])
    tender, (first, second, third) = made.tender, made.bids
    path = f"/api/v1/tenders/{tender.id}/price"
    mine = office["headers"]["mine"]

    async def sheet() -> Any:
        return (await api.get(path, headers=mine)).raise_for_status().json()

    assert (await sheet())["rank_blocker_kind"] == "open_results"
    third.status = S.WITHDRAWN
    await price(db_session, tender, {second: 1020}, ranked=False)
    now = await sheet()
    assert now["rank_blocker_kind"] == "boq_missing"
    assert now["rank_blocker"].startswith("Upload the priced BOQ")
    assert sorted(b["rates"] for b in now["bidders"]) == [[], ["102"]]

    await price(db_session, tender, {first: 880, second: 1020})
    now = await sheet()
    assert (now["rank_blocker_kind"], now["can_rank"]) == (None, False)
    assert (Decimal(now["estimated_cost"]), Decimal(now["low_percent"])) == (1000, 10)
    assert [
        (r["label"], r["percent"], r["over_lowest"], r["unusually_low"])
        for r in now["ranking"]["order"]
    ] == [("L1", "-12.0", "0", True), ("L2", "2.0", "140", False)]
    assert now["comparative_at"] is None

    made_file = await api.post(f"{path}/comparative", json={"office": "Office"}, headers=mine)
    assert made_file.status_code == 200, made_file.text
    assert (await sheet())["comparative_at"] is not None


async def test_the_list_of_the_price_evaluation(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    def day(number: int) -> datetime:
        return datetime(2026, 1, number, tzinfo=UTC)

    mine = office["mine"]
    ranked = await make_tender(
        db_session,
        mine,
        [S.QUALIFIED, S.QUALIFIED, S.DISQUALIFIED],
        reference_no="A",
        region="pune",
        bid_submission_end=day(1),
    )
    first, second, third = ranked.bids
    await price(db_session, ranked.tender, {first: 960, second: 800}, others=[third])
    waits = await make_tender(
        db_session, mine, [S.QUALIFIED] * 2, reference_no="B", bid_submission_end=day(2)
    )
    await price(db_session, waits.tender, {waits.bids[0]: 900}, ranked=False)
    sealed = [S.QUALIFIED, S.UNDER_EVALUATION, S.SUBMITTED, S.WITHDRAWN]
    await make_tender(db_session, mine, sealed, reference_no="C", bid_submission_end=day(3))
    await make_tender(
        db_session,
        mine,
        [S.QUALIFIED],
        reference_no="D",
        status=TenderStatus.AWARDED,
        title="Solar rooftop",
        created_at=day(5),
    )
    await make_tender(db_session, mine, [], reference_no="no bids yet")
    await make_tender(db_session, office["other"], sealed, reference_no="E")

    page = await get(api, office, "evaluator", "/prices")
    assert page["total"] == 4
    names = ("reference_no", "stage", "bidders", "qualified", "undecided", "boqs", "stale")
    assert [tuple(t[n] for n in names) for t in page["items"]] == [
        ("B", "prices", 2, 2, 0, 1, False),
        ("A", "prices", 3, 2, 0, 2, False),
        ("C", "technical", 3, 1, 2, 0, False),
        ("D", "awarded", 1, 1, 0, 0, False),
    ]
    assert [t["lowest"] for t in page["items"]] == [
        [],
        [{"company": "Firm 1", "total": "800", "percent": "-20.0", "unusually_low": True}],
        [],
        [],
    ]

    async def found(query: str) -> list[str]:
        items = (await get(api, office, "mine", f"/prices?{query}"))["items"]
        return [t["reference_no"] for t in items]

    assert await found("stage=technical") == ["C"]
    assert await found("region=pune") == ["A"]
    assert await found("region=none") == ["B", "C", "D"]
    assert await found("search=firm 2") == ["A", "C"]
    assert await found("search=firm 3") == []  # withdrawn
    assert await found("search=ROOF firm") == ["D"]
    assert await found("search=%25") == []
    assert await found("created_from=2026-02-01") == ["B", "A", "C"]
    assert await found("created_to=2026-01-05") == ["D"]
    assert await found("created_to=2026-01-04") == []
    assert await found("limit=1&offset=1") == ["A"]
    assert len((await get(api, office, "admin", "/prices"))["items"]) == 5
    for bad in ("stage=bids_open", "limit=51", "created_from=soon"):
        response = await api.get(f"{API}/prices?{bad}", headers=office["headers"]["mine"])
        assert response.status_code == 422, bad


async def test_the_figures_of_a_year(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    mine = office["mine"]
    this_year = datetime(2026, 8, 1, tzinfo=UTC)
    ranked = await make_tender(
        db_session,
        mine,
        [S.QUALIFIED, S.QUALIFIED, S.DISQUALIFIED],
        reference_no="A",
        created_at=this_year,
    )
    a, b, c = ranked.bids
    (await result_of(db_session, c, ranked.criteria[0])).officer_status = ResultStatus.NOT_MET
    db_session.add_all(
        [
            paper(ranked.tender, "pan_details", bid_id=a.id, extracted={"fields": {}}),
            paper(ranked.tender, "pan_details", bid_id=b.id),  # not read
        ]
    )
    await price(db_session, ranked.tender, {a: 850, b: 950}, others=[c])
    going = await make_tender(
        db_session,
        mine,
        [S.UNDER_EVALUATION, S.UNDER_EVALUATION, S.SUBMITTED, S.SHORTFALL, S.WITHDRAWN],
        reference_no="B",
        created_at=this_year,
    )
    unclear = await result_of(db_session, going.bids[0], going.criteria[0])
    unclear.system_status = ResultStatus.UNCLEAR
    optional = await result_of(db_session, going.bids[1], going.criteria[2])
    optional.system_status = ResultStatus.NOT_MET
    await make_tender(db_session, mine, [S.SUBMITTED], created_at=this_year)  # nothing checked
    cancelled = {"status": TenderStatus.CANCELLED, "created_at": this_year}
    await make_tender(db_session, mine, [S.QUALIFIED], **cancelled)
    before = datetime(2026, 3, 1, tzinfo=UTC)
    await make_tender(db_session, mine, [S.QUALIFIED], reference_no="OLD", created_at=before)
    await make_tender(db_session, office["other"], [S.QUALIFIED], created_at=this_year)
    await db_session.commit()

    now = await get(api, office, "evaluator", "/reports?year=2026")
    items = now.pop("items")
    years = now.pop("years")
    assert set(years) >= {2025, 2026}
    assert years == sorted(years, reverse=True)
    assert now == {
        "year": 2026,
        "tenders": 3,
        "with_results": 2,
        "bidders_checked": 6,
        "documents_read": 1,
        "qualified": 2,
        "below_estimate": "150.00",
        "percent": "-15.0",
        "reasons": [{"title": "A", "bidders": 2}],
    }
    assert [(t["reference_no"], t["stage"], t["final"], t["bids"]) for t in items] == [
        (
            "A",
            "prices",
            True,
            {"total": 3, "qualified": 2, "clarification": 0, "disqualified": 1, "pending": 0},
        ),
        (
            "B",
            "technical",
            False,
            {"total": 4, "qualified": 0, "clarification": 2, "disqualified": 0, "pending": 2},
        ),
    ]
    assert [(p["company"], p["label"], p["percent"]) for p in items[0]["prices"]] == [
        ("Firm 0", "L1", "-15.0"),
        ("Firm 1", "L2", "-5.0"),
    ]
    assert [(t["boq_items"], t["low_percent"]) for t in items] == [(1, "10"), (0, "10")]
    old = await get(api, office, "mine", "/reports?year=2025")
    assert [t["reference_no"] for t in old["items"]] == ["OLD"]
    assert (old["below_estimate"], old["percent"]) == (None, None)

    # A result that no longer stands: the price is not counted until the bids are ranked again
    b.verification_dirty = True
    await db_session.commit()
    now = await get(api, office, "mine", "/reports?year=2026")
    assert (now["qualified"], now["below_estimate"]) == (1, None)
    assert (now["items"][0]["final"], now["items"][0]["prices"]) == (False, [])


async def test_the_screens_do_not_cost_more_with_more_tenders(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    async def cost(path: str) -> int:
        async with counted(db_session) as sent:
            await get(api, office, "mine", path)
        return len(sent)

    paths = ("/prices", "/reports")
    await make_tender(db_session, office["mine"], [S.QUALIFIED, S.UNDER_EVALUATION])
    few = [await cost(path) for path in paths]
    for _ in range(6):
        await make_tender(db_session, office["mine"], [S.QUALIFIED, S.UNDER_EVALUATION])
    assert [await cost(path) for path in paths] == few


@pytest.mark.parametrize("path", ["/prices", "/reports"])
async def test_only_staff_may_look(
    api: httpx.AsyncClient, office: dict[str, Any], path: str
) -> None:
    assert (await api.get(f"{API}{path}")).status_code == 401
    bidder = await api.get(f"{API}{path}", headers=office["headers"]["bidder"])
    assert bidder.status_code == 403
