"""One click passes the open items of one major check, but never a fail."""

from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs.runner import SessionFactory
from app.models import AuditLog
from app.services.storage import Storage
from tests.test_document_parts import upload
from tests.test_officer_flow import officer_flow

VALUES = {
    "FEE": {"required_amount": 0},
    "EMD": {"required_amount": 38100, "exemption_allowed": "no"},
}
REASON = "I looked at these pages myself."


async def test_open_items_are_passed_together_with_one_reason(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await flow.ok("PUT", f"{await upload(flow, 1)}/type", {"doc_type": "technical_other"})
    await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    for code in ("PACT", "SITE"):
        await flow.ok("POST", f"{flow.tender}/criteria", {"title": f"Signed {code}", "code": code})
    draft = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    bid = await flow.ok("POST", f"{flow.bid}/evaluation/confirm", flow.items(draft, **VALUES))
    first = {r["code"]: r for r in bid["results"]}
    assert [first[c]["system_status"] for c in ("PACT", "SITE", "FEE", "LICENCE")] == [
        "UNCLEAR",
        "UNCLEAR",
        "NOT_APPLICABLE",
        "NOT_MET",
    ]

    async def pass_all(*codes: str, note: str | None = REASON) -> httpx.Response:
        body: dict[str, Any] = {"criteria": [first[c]["criterion_id"] for c in codes], "note": note}
        return await flow.call("POST", f"{flow.bid}/evaluation/pass-together", body)

    async def decided() -> dict[str, Any]:
        view = await flow.ok("GET", f"{flow.bid}/evaluation")
        return {r["code"]: (r["officer_status"], r["officer_note"]) for r in view["results"]}

    refused = await pass_all("PACT", "LICENCE")  # a fail among them: nothing is passed
    assert refused.status_code == 422 and "LICENCE" in refused.text
    assert (await pass_all("PACT", note="ok")).status_code == 422
    assert set((await decided()).values()) == {(None, None)}

    assert (await pass_all("PACT", "SITE", "FEE")).status_code == 200
    after = await decided()
    assert after["PACT"] == after["SITE"] == ("MET", REASON)
    assert after["FEE"] == ("NOT_APPLICABLE", None)
    assert after["LICENCE"] == (None, None)
    entries = await db_session.scalars(
        select(AuditLog).where(AuditLog.action == "evaluation.decided")
    )
    assert {(e.after or {})["criterion"] for e in entries} == {"PACT", "SITE", "FEE"}

    assert (await pass_all("PACT")).status_code == 409  # answered already: an old screen
