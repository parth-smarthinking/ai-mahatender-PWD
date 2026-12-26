"""What the pages of one bidder show besides the results: the letter's text, who decided."""

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.storage.s3 import Storage
from app.models import UserRole
from app.workers.runner import SessionFactory
from tests.conftest import RecordingQueue
from tests.helpers import auth, make_department, make_user
from tests.test_officer_flow import officer_flow
from tests.test_signatures import add_file, pages_of_a_bid, search


async def test_the_text_of_the_letter(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    path = f"{flow.bid}/shortfall"
    await flow.upload("electrical_contractor_licence")
    missing = [{"name": "Site photos", "reason": "Not in the file"}, {"name": "Work order"}]
    before = (await flow.ok("POST", f"{path}/preview", {"missing": missing}))["letter"]
    assert [row[1] for row in before["rows"]] == ["Site photos", "Work order"]
    assert before["rows"][0][3] == "Not in the file" and before["opening"] and before["sign"]
    assert (await flow.call("GET", f"{path}/letter/text")).status_code == 404  # none is raised yet

    await flow.ok("POST", path, {"missing": missing})
    saved = await flow.ok("GET", f"{path}/letter/text")
    assert saved == before
    assert (await flow.call("GET", f"{path}/letter/text", headers=evaluator)).status_code == 200
    elsewhere = await make_department(db_session, "PWD_ELSE")
    await make_user(db_session, "else@pwd.test", UserRole.TENDER_OFFICER, elsewhere)
    stranger = await auth(api, "else@pwd.test")
    assert (await flow.call("GET", f"{path}/letter/text", headers=stranger)).status_code == 404


async def test_who_decided_a_signature(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await add_file(flow, db_session, pages_of_a_bid())
    found = await search(flow, queue)
    assert {s["decided_by"] for s in found} == {None}
    body = {"status": "approved"}
    after = await flow.ok("PUT", f"{flow.bid}/signatures/{found[0]['id']}", body)
    me = (await flow.ok("GET", "/api/v1/auth/me"))["full_name"]
    # The second one passed because it looks the same: nobody decided it
    assert [s["decided_by"] for s in after["signatures"]] == [me, None, None]
    back = await flow.ok("PUT", f"{flow.bid}/signatures/{found[0]['id']}", {"status": "review"})
    assert back["signatures"][0]["decided_by"] is None
