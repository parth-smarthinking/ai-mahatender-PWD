"""What the tender pages show: the state of a tender, the filters of the list, and the versions of
the checklist."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BidStatus, TenderChecklist, TenderSource, TenderStatus, UserRole
from tests.helpers import auth, make_department, make_user
from tests.test_dashboard import draft, get, make_tender, office

__all__ = ["office"]  # the fixture


async def test_the_state_of_every_tender_and_the_filters(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    mine, now, s = office["mine"], datetime.now(UTC), BidStatus
    soon, past = now + timedelta(days=9), now - timedelta(days=9)
    working = draft(mine, "1")
    db_session.add(working)
    await db_session.flush()
    made = datetime(2026, 4, 1, 1, tzinfo=UTC)

    async def add(name: str, statuses: list[BidStatus], **values: Any) -> Any:
        nonlocal made
        made += timedelta(days=1)
        return await make_tender(
            db_session, mine, statuses, reference_no=name, **{"created_at": made, **values}
        )

    await add("A", [], draft_id=working.id, bid_submission_end=past)
    await add("B", [], bid_submission_end=soon)
    await add("C", [], bid_submission_end=soon, status=TenderStatus.PUBLISHED)
    await add("D", [s.WITHDRAWN], bid_submission_end=past, source=TenderSource.GENERATED)
    await add("E", [s.QUALIFIED, s.SUBMITTED], bid_submission_end=soon + timedelta(days=1))
    await add("F", [s.QUALIFIED, s.DISQUALIFIED], region="pune")
    again = await add("G", [s.QUALIFIED])
    again.bids[0].verification_dirty = True
    await add("H", [s.QUALIFIED], status=TenderStatus.AWARDED)
    await add("I", [s.QUALIFIED], status=TenderStatus.CANCELLED)
    await db_session.commit()

    page = await get(api, office, "mine", "/tenders?limit=50")
    assert {t["reference_no"]: t["state"] for t in page["items"]} == {
        "A": "draft",
        "B": "draft",
        "C": "published",
        "D": "bid_closed",
        "E": "under_evaluation",
        "F": "evaluated",
        "G": "under_evaluation",
        "H": "awarded",
        "I": "cancelled",
    }

    async def found(query: str) -> str:
        result = await get(api, office, "mine", f"/tenders?limit=50&{query}")
        assert result["total"] == len(result["items"])
        return "".join(t["reference_no"] for t in result["items"])

    assert await found("state=draft") == "BA"
    assert await found("state=evaluated&region=pune") == "F"
    assert await found("source=generated") == "D"
    assert await found("created_from=2026-04-08") == "IHG"
    assert await found("created_from=2026-04-03&created_to=2026-04-04") == "CB"
    # Without a closing date first, then the latest closing date
    assert await found("sort=bid_end") == "IHGFECBDA"
    for bad in ("state=nothing", "source=x", "sort=x", "created_from=yesterday"):
        answer = await api.get(
            f"/api/v1/dashboard/tenders?{bad}", headers=office["headers"]["mine"]
        )
        assert answer.status_code == 422, bad

    one = await get(api, office, "mine", f"/tenders/{again.tender.id}")
    assert (one["state"], one["bids"]["total"], one["source"]) == (
        "under_evaluation",
        1,
        "uploaded",
    )
    for who, code in (("other", 404), ("bidder", 403)):
        answer = await api.get(
            f"/api/v1/dashboard/tenders/{again.tender.id}", headers=office["headers"][who]
        )
        assert answer.status_code == code


async def test_the_versions_of_a_checklist(
    api: httpx.AsyncClient, db_session: AsyncSession
) -> None:
    mine = await make_department(db_session, "PWD_V")
    other = await make_department(db_session, "PWD_W")
    officer = await make_user(db_session, "v@pwd.test", UserRole.TENDER_OFFICER, mine)
    await make_user(db_session, "w@pwd.test", UserRole.TENDER_OFFICER, other)
    made = await make_tender(db_session, mine, [])
    assert made.checklist is not None
    first = made.checklist
    first.superseded_at = datetime.now(UTC)
    await db_session.flush()
    db_session.add(
        TenderChecklist(
            id=uuid.uuid4(),
            tender_id=made.tender.id,
            version=2,
            sources=[{"filename": "notice.pdf"}, {"filename": "corrigendum.pdf"}],
            tender_values={},
            confirmed_by_id=officer.id,
            confirmed_at=datetime(2026, 5, 1, tzinfo=UTC),
        )
    )
    await db_session.commit()
    path = f"/api/v1/tenders/{made.tender.id}/criteria/versions"
    rows = (await api.get(path, headers=await auth(api, "v@pwd.test"))).raise_for_status().json()
    assert [(r["version"], r["confirmed_by"], r["in_force"]) for r in rows] == [
        (2, officer.full_name, True),
        (1, None, False),
    ]
    assert rows[0]["sources"] == ["notice.pdf", "corrigendum.pdf"]
    assert (await api.get(path, headers=await auth(api, "w@pwd.test"))).status_code == 404
