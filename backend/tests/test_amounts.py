"""Amounts the AI wrote with a wrong digit are corrected to what the page says."""

import uuid
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.correct_amounts import correct_stored
from app.models import AuditLog, Bid, Document
from app.modules.documents.amounts import CORRECTED, correct_amounts, corrected
from tests.test_officer_flow import SessionFactory, Storage, httpx, officer_flow

QUOTE = (
    "Revenue from Operations 2,84,17,96,296 Less: Taxes 42,57,40,176 = 2,41,60,56,119; "
    "1,58,43,25,305 less 25,55,03,118 = 1,32,87,22,187"
)


@pytest.mark.parametrize(
    ("value", "quote", "right"),
    [
        (24160561119, QUOTE, 2416056119),  # one digit too many
        (13287422187, QUOTE, 1328722187),
        (241605619, "Total 2,41,60,56,19", None),  # as written
        (15286, "Fee Rs. 1,52,860/-", 152860),  # one left out
        (152680, "Fee Rs. 1,52,860/-", 152860),  # two swapped
        (152960, "Fee Rs. 1,52,860.00", 152860),  # one changed
        (2416056119, QUOTE, None),
        (12000000, "Rs. 1.2 crore", None),  # written another way
        (2841796000, "Rs. in lakhs 28,417.96", None),
        (152860, "Rs. 1,52,861 and Rs. 1,52,869", None),  # which one? left alone
        (2500, "Rs. 25,000", None),  # too short to be sure
        (152860, None, None),
        ("152861", "1,52,860", None),
    ],
)
def test_a_slipped_digit_is_corrected_from_the_quote(
    value: Any, quote: str | None, right: int | None
) -> None:
    assert corrected(value, quote) == right


def reading() -> dict[str, Any]:
    years = {"2024-25": 13287422187, "2025-26": 24160561119}
    return {
        "doc_type": "turnover_ca_certificate",
        "fields": {
            "turnover_by_fy": {"value": years, "page": 1, "quote": QUOTE, "confidence": 0.8},
            "udin": {"value": "26999034", "page": 1, "quote": "2699903", "confidence": 0.9},
        },
        "issues": ["No stamp"],
    }


def test_a_table_by_year_is_corrected_and_says_so() -> None:
    old = reading()
    new = correct_amounts(old)
    fact = new["fields"]["turnover_by_fy"]
    assert fact["value"] == {"2024-25": 1328722187, "2025-26": 2416056119}
    assert fact[CORRECTED] == old["fields"]["turnover_by_fy"]["value"]
    assert new["fields"]["udin"] == old["fields"]["udin"]  # not an amount
    assert len(new["issues"]) == 3 and old["issues"] == ["No stamp"]
    assert correct_amounts(new) is new  # nothing left to correct


async def test_saved_readings_are_corrected_once_and_verified_again(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    uploaded = await flow.upload("work_completion_certificate")
    document = await db_session.get(Document, uuid.UUID(uploaded["id"]))
    assert document is not None and document.bid_id is not None
    document.extracted = reading()
    bid = await db_session.get(Bid, document.bid_id)
    assert bid is not None
    bid.verification_dirty = False
    await db_session.commit()
    assert len(await correct_stored(db_session)) == 2
    await db_session.commit()
    assert bid.verification_dirty
    action = AuditLog.action == "document.amounts_corrected"
    assert len(list(await db_session.scalars(select(AuditLog).where(action)))) == 1
    assert await correct_stored(db_session) == []
