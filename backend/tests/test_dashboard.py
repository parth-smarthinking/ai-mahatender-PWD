"""The overview screens: right numbers, one page at a time, only the user's own department."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bid,
    BidStatus,
    Company,
    Criterion,
    CriterionMethod,
    CriterionResult,
    Department,
    Document,
    DocumentStatus,
    ResultStatus,
    Tender,
    TenderChecklist,
    TenderStatus,
    UserRole,
)
from app.modules.checklists.versions import active_checklist, source_documents, source_manifest
from app.modules.evaluation.validity import (
    FINAL_BID_STATUSES,
    final_decisions_needing_review,
    technical_revision,
)
from app.modules.pricing.sheet import rank, ranked_entry
from tests.helpers import auth, make_department, make_user

API = "/api/v1/dashboard"


@dataclass
class Made:
    tender: Tender
    checklist: TenderChecklist | None
    criteria: list[Criterion]
    bids: list[Bid]


def paper(tender: Tender, doc_type: str | None = "nit", **values: Any) -> Document:
    return Document(
        **{
            "tender_id": tender.id,
            "doc_type": doc_type,
            "original_filename": "सूचना notice.pdf",
            "storage_key": f"tests/{uuid.uuid4()}",
            "content_type": "application/pdf",
            "size_bytes": 1,
            "sha256": uuid.uuid4().hex * 2,
            "status": DocumentStatus.PROCESSED,
            **values,
        }
    )


async def make_tender(
    session: AsyncSession,
    department: Department,
    statuses: list[BidStatus],
    *,
    papers: int = 2,
    versioned: bool = True,
    **values: Any,
) -> Made:
    """A tender whose bids are all checked and decided against its confirmed checklist."""
    tender = Tender(
        **{
            "department_id": department.id,
            "reference_no": f"T-{uuid.uuid4().hex[:8]}",
            "title": "Street lights",
            "work_category": "pwd_electrical",
            "estimated_cost": Decimal(1000),
            "details": {},
            **values,
        }
    )
    session.add(tender)
    await session.flush()
    session.add_all([paper(tender, kind) for kind in ("nit", "dtp", "corrigendum")[:papers]])
    await session.flush()
    checklist = None
    if versioned:
        checklist = TenderChecklist(
            tender_id=tender.id,
            version=1,
            sources=source_manifest(await source_documents(session, tender.id)),
            tender_values={},
            confirmed_at=datetime.now(UTC),
        )
        session.add(checklist)
        await session.flush()
    criteria = [
        Criterion(
            tender_id=tender.id,
            checklist_id=checklist.id if checklist else None,
            code=code,
            title=code,
            method=CriterionMethod.MANUAL,
            mandatory=mandatory,
        )
        for code, mandatory in (("A", True), ("B", True), ("C", False))
    ]
    session.add_all(criteria)
    bids = []
    for number, status in enumerate(statuses):
        company = Company(name=f"Firm {number}")
        session.add(company)
        await session.flush()
        bid = Bid(tender_id=tender.id, company_id=company.id, status=status)
        session.add(bid)
        bids.append(bid)
    await session.flush()
    decided = {BidStatus.QUALIFIED, BidStatus.DISQUALIFIED}
    session.add_all(
        CriterionResult(
            bid_id=bid.id,
            criterion_id=criterion.id,
            system_status=ResultStatus.MET,
            system_reason="",
            evaluated_at=datetime.now(UTC),
            officer_status=ResultStatus.MET
            if bid.status in decided and criterion.mandatory
            else None,
        )
        for bid in bids
        if bid.status is not BidStatus.SUBMITTED
        for criterion in criteria
    )
    await session.commit()
    return Made(tender, checklist, criteria, bids)


async def result_of(session: AsyncSession, bid: Bid, criterion: Criterion) -> CriterionResult:
    row = await session.scalar(
        select(CriterionResult).where(
            CriterionResult.bid_id == bid.id, CriterionResult.criterion_id == criterion.id
        )
    )
    assert row is not None
    return row


# --- does a result still stand? ----------------------------------------------------------------


async def in_python(session: AsyncSession, tender: Tender, bids: list[Bid]) -> set[uuid.UUID]:
    """The rule as it was written before it became one query, to compare with."""
    final = [bid for bid in bids if bid.status in FINAL_BID_STATUSES]
    checklist = await active_checklist(session, tender.id)
    if not final or checklist is None:
        return set()
    if checklist.sources != source_manifest(await source_documents(session, tender.id)):
        return {bid.id for bid in final}
    mandatory = set(
        await session.scalars(
            select(Criterion.id).where(
                Criterion.checklist_id == checklist.id, Criterion.mandatory.is_(True)
            )
        )
    )
    if not mandatory:
        return {bid.id for bid in final}
    stale = set()
    for bid in final:
        decided = await session.scalars(
            select(CriterionResult.criterion_id).where(
                CriterionResult.bid_id == bid.id,
                CriterionResult.criterion_id.in_(mandatory),
                CriterionResult.officer_status.is_not(None),
                CriterionResult.system_changed_since_decision.is_(False),
            )
        )
        if bid.verification_dirty or set(decided) != mandatory:
            stale.add(bid.id)
    return stale


CASES = {
    "nothing changed": 0,
    "no tender paper": 0,
    "not versioned": 0,
    "a bidder paper is no tender paper": 0,
    "a later boq is no source": 0,
    "optional requirement open": 0,
    "new corrigendum": 2,
    "paper replaced": 2,
    "paper renamed": 2,
    "paper removed": 2,
    "checklist superseded": 2,
    "nothing mandatory": 2,
    "file added to one bid": 1,
    "one decision open": 1,
    "system answer changed": 1,
    "result missing": 1,
}


@pytest.mark.parametrize(("case", "expected"), CASES.items())
async def test_the_query_and_the_rule_agree(
    db_session: AsyncSession, case: str, expected: int
) -> None:
    department = await make_department(db_session, "PWD_RULE")
    made = await make_tender(
        db_session,
        department,
        [BidStatus.QUALIFIED, BidStatus.DISQUALIFIED, BidStatus.UNDER_EVALUATION],
        papers=0 if case == "no tender paper" else 2,
        versioned=case != "not versioned",
    )
    tender, bid = made.tender, made.bids[0]
    notice = await db_session.scalar(select(Document).where(Document.tender_id == tender.id))
    if case == "a bidder paper is no tender paper":
        db_session.add(paper(tender, "nit", bid_id=bid.id))
    elif case == "a later boq is no source":
        db_session.add(paper(tender, "boq"))
    elif case == "optional requirement open":
        (await result_of(db_session, bid, made.criteria[2])).system_changed_since_decision = True
    elif case == "new corrigendum":
        db_session.add(paper(tender, "corrigendum"))
    elif case == "paper replaced":
        assert notice is not None
        notice.sha256 = "0" * 64
    elif case == "paper renamed":
        assert notice is not None
        notice.original_filename = 'other "name".pdf'
    elif case == "paper removed":
        await db_session.delete(notice)
    elif case == "checklist superseded":
        assert made.checklist is not None
        made.checklist.superseded_at = datetime.now(UTC)
        await db_session.flush()
        again = TenderChecklist(
            tender_id=tender.id,
            version=2,
            sources=made.checklist.sources,
            tender_values={},
            confirmed_at=datetime.now(UTC),
        )
        db_session.add(again)
        await db_session.flush()
        db_session.add(
            Criterion(
                tender_id=tender.id,
                checklist_id=again.id,
                code="A",
                title="A",
                method=CriterionMethod.MANUAL,
            )
        )
    elif case == "nothing mandatory":
        for criterion in made.criteria:
            criterion.mandatory = False
    elif case == "file added to one bid":
        bid.verification_dirty = True
    elif case == "one decision open":
        (await result_of(db_session, bid, made.criteria[1])).officer_status = None
    elif case == "system answer changed":
        (await result_of(db_session, bid, made.criteria[0])).system_changed_since_decision = True
    elif case == "result missing":
        await db_session.delete(await result_of(db_session, bid, made.criteria[0]))
    await db_session.commit()

    found = await final_decisions_needing_review(db_session, tender, made.bids)
    assert found == await in_python(db_session, tender, made.bids)
    assert len(found) == expected


# --- the screens -------------------------------------------------------------------------------


@asynccontextmanager
async def counted(session: AsyncSession) -> AsyncIterator[list[str]]:
    """The SQL sent meanwhile."""
    sent: list[str] = []
    connection = (await session.connection()).sync_connection

    def note(_c: Any, _cur: Any, statement: str, *_: Any) -> None:
        if statement.lstrip().upper().startswith(("SELECT", "WITH")):
            sent.append(statement)

    event.listen(connection, "before_cursor_execute", note)
    try:
        yield sent
    finally:
        event.remove(connection, "before_cursor_execute", note)


@pytest.fixture
async def office(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    mine = await make_department(db_session, "PWD_MINE")
    other = await make_department(db_session, "PWD_OTHER")
    await make_user(db_session, "mine@pwd.test", UserRole.EVALUATOR, mine)
    await make_user(db_session, "other@pwd.test", UserRole.TENDER_OFFICER, other)
    await make_user(db_session, "admin@pwd.test", UserRole.ADMIN)
    await make_user(db_session, "bidder@pwd.test", UserRole.BIDDER)
    headers = {n: await auth(api, f"{n}@pwd.test") for n in ("mine", "other", "admin", "bidder")}
    return {"mine": mine, "other": other, "headers": headers}


async def get(api: httpx.AsyncClient, office: dict[str, Any], who: str, path: str) -> Any:
    response = await api.get(f"{API}{path}", headers=office["headers"][who])
    return response.raise_for_status().json()


async def test_totals_and_what_waits(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    empty = await get(api, office, "mine", "/summary")
    assert empty["tenders"] == 0 and empty["bids"]["total"] == 0 and empty["attention"] == 0

    s = BidStatus
    first = await make_tender(
        db_session,
        office["mine"],
        [
            s.QUALIFIED,
            s.QUALIFIED,
            s.QUALIFIED,
            s.DISQUALIFIED,
            s.SUBMITTED,
            s.UNDER_EVALUATION,
            s.SHORTFALL,
            s.CLARIFICATION_REQUESTED,
            s.WITHDRAWN,
        ],
        reference_no="MINE/1",
    )
    first.bids[0].quoted_amount = Decimal(890)  # 11% below: unusually low
    first.bids[1].quoted_amount = Decimal(900)  # exactly 10%: not
    first.bids[2].verification_dirty = True
    await make_tender(db_session, office["mine"], [s.QUALIFIED], status=TenderStatus.EVALUATED)
    await make_tender(db_session, office["mine"], [s.QUALIFIED], status=TenderStatus.CANCELLED)
    await make_tender(db_session, office["other"], [s.QUALIFIED, s.UNDER_EVALUATION])
    await db_session.commit()

    totals = await get(api, office, "mine", "/summary")
    assert (totals["tenders"], totals["active_tenders"]) == (3, 1)
    assert totals["bids"] == {
        "total": 9,
        "qualified": 3,
        "disqualified": 1,
        "needs_review": 1,
        "waiting": 2,
        "pending": 2,
    }
    todo = await get(api, office, "mine", "/attention")
    assert todo["total"] == totals["attention"] == 3
    assert [
        (i["kind"], i["company"], i["undecided"], i["percent_below"]) for i in todo["items"]
    ] == [
        ("verify_again", "Firm 2", None, None),
        ("decide", "Firm 5", 2, None),
        ("low_price", "Firm 0", None, "11.0"),
    ]
    pages = [await get(api, office, "mine", f"/attention?limit=1&offset={n}") for n in range(4)]
    assert [p["items"] for p in pages] == [[i] for i in todo["items"]] + [[]]

    assert (await get(api, office, "other", "/summary"))["bids"]["total"] == 2
    assert (await get(api, office, "admin", "/summary"))["bids"]["total"] == 11


async def test_tender_pages_and_their_filters(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    for number in range(5):
        await make_tender(
            db_session,
            office["mine"],
            [BidStatus.QUALIFIED] * number,
            reference_no=f"PWD/{number}",
            title="100% LED" if number == 3 else "Wiring",
            region="mumbai" if number % 2 else None,
            created_at=datetime(2026, 1, number + 1, tzinfo=UTC),
        )
    await make_tender(db_session, office["other"], [], reference_no="PWD/other")

    page = await get(api, office, "mine", "/tenders?limit=2&offset=1")
    assert page["total"] == 5
    assert [(t["reference_no"], t["bids"]["qualified"]) for t in page["items"]] == [
        ("PWD/3", 3),
        ("PWD/2", 2),
    ]
    assert page["items"][0]["ranking"] is None

    async def found(query: str) -> list[str]:
        result = await get(api, office, "mine", f"/tenders?{query}")
        assert result["total"] == len(result["items"])
        return [t["reference_no"] for t in result["items"]]

    assert await found("region=mumbai") == ["PWD/3", "PWD/1"]
    assert await found("search=pwd/4") == ["PWD/4"]
    assert await found("search=100%25") == ["PWD/3"]  # a sign, not "anything"
    assert await found("search=_") == []
    assert await found("search=other") == []  # another department's
    assert await found("status=cancelled") == []
    assert len((await get(api, office, "admin", "/tenders"))["items"]) == 6

    for bad in ("limit=0", "limit=51", "offset=-1", "status=nothing"):
        response = await api.get(f"{API}/tenders?{bad}", headers=office["headers"]["mine"])
        assert response.status_code == 422, bad


async def test_a_page_does_not_cost_more_with_more_tenders(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    async def cost(path: str) -> int:
        async with counted(db_session) as sent:
            await get(api, office, "mine", path)
        return len(sent)

    paths = ("/summary", "/attention", "/tenders", "/tenders?limit=5")
    statuses = [BidStatus.QUALIFIED, BidStatus.UNDER_EVALUATION]
    await make_tender(db_session, office["mine"], statuses)
    few = [await cost(path) for path in paths]
    for _ in range(12):
        await make_tender(db_session, office["mine"], statuses)
    assert [await cost(path) for path in paths] == few
    assert max(few) <= 6


async def test_the_saved_ranking_and_whether_it_stands(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    made = await make_tender(db_session, office["mine"], [BidStatus.QUALIFIED] * 3)
    tender, bids = made.tender, made.bids
    totals = dict(zip((str(b.id) for b in bids), map(Decimal, (900, 950, 900)), strict=True))
    ranked = {
        **ranked_entry(rank(totals), "Officer"),
        "technical_revision": await technical_revision(db_session, tender, bids),
    }
    tender.details = {"price": {"items": [], "bids": {}, "ranked": ranked}}
    await db_session.commit()

    async def ranking() -> Any:
        return (await get(api, office, "mine", "/tenders"))["items"][0]["ranking"]

    now = await ranking()
    assert now["stale"] is False
    assert {(r["company"], r["label"], r["total"]) for r in now["lowest"]} == {
        ("Firm 0", "L1 (tie)", "900"),
        ("Firm 2", "L1 (tie)", "900"),
    }
    price = await api.get(f"/api/v1/tenders/{tender.id}/price", headers=office["headers"]["mine"])
    assert price.json()["ranking"]["stale"] is False

    # Decided again: the same bids qualify, but it is another decision
    (await result_of(db_session, bids[1], made.criteria[0])).decided_at = datetime.now(UTC)
    await db_session.commit()
    assert (await ranking())["stale"] is True


async def test_the_bids_of_one_tender(
    api: httpx.AsyncClient, db_session: AsyncSession, office: dict[str, Any]
) -> None:
    s = BidStatus
    made = await make_tender(
        db_session, office["mine"], [s.QUALIFIED, s.UNDER_EVALUATION, s.WITHDRAWN, s.SUBMITTED]
    )
    for number, bid in enumerate(made.bids):
        bid.created_at = datetime(2026, 1, number + 1, tzinfo=UTC)
    made.bids[0].verification_dirty = True
    whole = paper(made.tender, None, bid_id=made.bids[1].id, quality={"ai_status": "reading"})
    db_session.add_all([whole, paper(made.tender, None, bid_id=made.bids[1].id)])
    await db_session.flush()
    db_session.add(
        paper(
            made.tender,
            "gst_certificate",
            bid_id=made.bids[1].id,
            part_of=whole.id,
            page_from=1,
            page_to=1,
        )
    )
    await db_session.commit()

    path = f"/tenders/{made.tender.id}/bids"
    page = await get(api, office, "mine", path)
    assert page["total"] == 3
    names = ("company", "needs_review", "undecided", "documents", "documents_pending")
    assert [tuple(b[n] for n in names) for b in page["items"]] == [
        ("Firm 0", True, 0, 0, 0),
        ("Firm 1", False, 2, 2, 1),
        ("Firm 3", False, 0, 0, 0),
    ]
    assert [
        b["company"] for b in (await get(api, office, "mine", f"{path}?limit=1&offset=1"))["items"]
    ] == ["Firm 1"]
    hidden = await api.get(f"{API}{path}", headers=office["headers"]["other"])
    assert hidden.status_code == 404


@pytest.mark.parametrize("path", ["/summary", "/attention", "/tenders"])
async def test_only_staff_may_look(
    api: httpx.AsyncClient, office: dict[str, Any], path: str
) -> None:
    assert (await api.get(f"{API}{path}")).status_code == 401
    bidder = await api.get(f"{API}{path}", headers=office["headers"]["bidder"])
    assert bidder.status_code == 403
