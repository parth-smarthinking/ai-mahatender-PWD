"""Database tests: run against a real PostgreSQL test database (see conftest.py)."""

from decimal import Decimal

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, delete, func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    AuditLog,
    Base,
    Bid,
    BidStatus,
    Company,
    Criterion,
    CriterionMethod,
    Department,
    Document,
    Tender,
    TenderStatus,
)


async def make_tender(session: AsyncSession, ref: str = "PWDE-2026-001") -> Tender:
    """A small tender shaped like our synthetic sample: 2 criteria, 1 bid, 2 documents."""
    department = Department(code=f"DEPT-{ref}", name="PWD Electrical")
    company = Company(name="Suryaprakash Electricals", pan="AAAPS1234A")
    tender = Tender(
        department=department,
        reference_no=ref,
        title="Electrification of district hospital",
        work_category="pwd_electrical",
        estimated_cost=Decimal("13454500.00"),
        emd_amount=Decimal("134600.00"),
        criteria=[
            Criterion(
                code="C1",
                title="Valid electrical contractor licence",
                method=CriterionMethod.RULE,
                sort_order=1,
            ),
            Criterion(
                code="C3",
                title="Average annual turnover",
                method=CriterionMethod.LLM_RULE,
                params={"min_percent_of_estimate": 50},
                sort_order=3,
            ),
        ],
    )
    bid = Bid(tender=tender, company=company)
    tender.documents = [
        Document(
            original_filename="nit.pdf",
            storage_key=f"{ref}/nit.pdf",
            content_type="application/pdf",
            size_bytes=1000,
            sha256="a" * 64,
        ),
        Document(
            bid=bid,
            doc_type="electrical_contractor_licence",
            original_filename="licence.pdf",
            storage_key=f"{ref}/b1/licence.pdf",
            content_type="application/pdf",
            size_bytes=2000,
            sha256="b" * 64,
        ),
    ]
    session.add(tender)
    await session.flush()
    return tender


def _diff(conn: Connection) -> list[object]:
    return list(compare_metadata(MigrationContext.configure(conn), Base.metadata))


async def test_migrations_match_models(db_session: AsyncSession) -> None:
    """If this fails, a model changed without a migration: run `make migration m="..."`."""
    conn = await db_session.connection()
    assert await conn.run_sync(_diff) == []


async def test_tender_with_children_round_trip(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    db_session.expunge_all()  # forget cached objects: the next read really hits the database

    loaded = await db_session.scalar(
        select(Tender)
        .where(Tender.id == tender.id)
        .options(
            selectinload(Tender.criteria),
            selectinload(Tender.bids).selectinload(Bid.documents),
        )
    )
    assert loaded is not None
    assert loaded.status is TenderStatus.DRAFT  # Python default applied
    assert [c.code for c in loaded.criteria] == ["C1", "C3"]  # ordered by sort_order
    assert loaded.criteria[1].params == {"min_percent_of_estimate": 50}  # JSONB round-trip
    assert loaded.bids[0].status is BidStatus.SUBMITTED
    assert [d.doc_type for d in loaded.bids[0].documents] == ["electrical_contractor_licence"]


async def test_money_is_exact(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    await db_session.refresh(tender)
    assert tender.estimated_cost == Decimal("13454500.00")
    # 10% of the estimate, as the abnormally-low-bid check will compute it: no float error
    assert tender.estimated_cost * Decimal("0.10") == Decimal("1345450.0000")


async def test_timestamps_are_filled_in_utc(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    await db_session.refresh(tender)
    assert tender.created_at.utcoffset() is not None  # time-zone aware, not "naive"


async def test_relationships_must_be_loaded_explicitly(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    db_session.expunge_all()
    loaded = await db_session.get(Tender, tender.id)
    assert loaded is not None
    with pytest.raises(InvalidRequestError):  # lazy="raise": no hidden queries
        _ = loaded.criteria


async def test_deleting_a_tender_deletes_its_children(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    await db_session.execute(delete(Tender).where(Tender.id == tender.id))

    for model in (Criterion, Bid, Document):
        count = await db_session.scalar(select(func.count()).select_from(model))
        assert count == 0, f"orphan rows left in {model.__tablename__}"
    # ...but the company still exists: companies outlive tenders
    assert await db_session.scalar(select(func.count()).select_from(Company)) == 1


async def test_company_can_bid_only_once_per_tender(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    company_id = tender.bids[0].company_id
    with pytest.raises(IntegrityError, match="uq_bids_tender_id_company_id"):
        async with db_session.begin_nested():  # savepoint: the failure doesn't spoil the test
            db_session.add(Bid(tender_id=tender.id, company_id=company_id))


async def test_database_rejects_unknown_status(db_session: AsyncSession) -> None:
    tender = await make_tender(db_session)
    with pytest.raises(IntegrityError, match="ck_tenders_tender_status"):
        async with db_session.begin_nested():
            await db_session.execute(
                text("UPDATE tenders SET status = 'approved_by_ai' WHERE id = :id"),
                {"id": tender.id},
            )


async def test_audit_log_is_insert_only(db_session: AsyncSession) -> None:
    entry = AuditLog(action="bid.status_changed", entity_type="bid", after={"status": "qualified"})
    db_session.add(entry)
    await db_session.flush()

    for sql in ("UPDATE audit_log SET action = 'edited'", "DELETE FROM audit_log"):
        with pytest.raises(DBAPIError, match="audit_log is insert-only"):
            async with db_session.begin_nested():
                await db_session.execute(text(sql))
