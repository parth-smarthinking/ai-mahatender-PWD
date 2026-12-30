"""The standard clauses: admin API, its rules, the audit log, and importing a master twice."""

from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog, Clause, UserRole
from app.modules.clauses.importing import import_master
from tests.helpers import auth, make_department, make_user
from tests.test_word_documents import CLAUSES

BASE = "/api/v1/clauses"
WHERE = {"division": "south_mumbai", "format": "A"}
NEW = {
    **WHERE,
    "section": "conditions",
    "title": "Test clause",
    "text": "Rs. {emd}/- by {bid_end_date}",
}


@pytest.fixture
async def admin(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, str]:
    await make_user(db_session, "admin@clauses.test", UserRole.ADMIN)
    return await auth(api, "admin@clauses.test")


async def make(api: httpx.AsyncClient, admin: dict[str, str], **more: Any) -> dict[str, Any]:
    made = await api.post(BASE, json={**NEW, **more}, headers=admin)
    assert made.status_code == 201, made.text
    return dict(made.json())


async def test_only_admins(api: httpx.AsyncClient, db_session: AsyncSession) -> None:
    department = await make_department(db_session, "CL")
    await make_user(db_session, "o@clauses.test", UserRole.TENDER_OFFICER, department)
    officer = await auth(api, "o@clauses.test")
    assert (await api.get(BASE, params=WHERE, headers=officer)).status_code == 403
    assert (await api.post(BASE, json=NEW, headers=officer)).status_code == 403
    assert (await api.get(BASE, params=WHERE)).status_code == 401


async def test_create_change_and_history(api: httpx.AsyncClient, admin: dict[str, str]) -> None:
    first = await make(api, admin)
    second = await make(api, admin, title="Second", labels=["lift", "cctv"], text="No blanks")
    assert (first["sort_order"], second["sort_order"]) == (10, 20)
    assert first["blanks"] == ["emd", "bid_end_date"] and second["labels"] == ["cctv", "lift"]

    url = f"{BASE}/{second['id']}"
    changed = await api.patch(url, json={"labels": ["lift"], "locked": True}, headers=admin)
    assert changed.status_code == 200 and changed.json()["labels"] == ["lift"]
    same = await api.patch(url, json={"locked": True}, headers=admin)  # nothing to record
    assert same.status_code == 200
    log = (await api.get(f"{url}/history", headers=admin)).json()
    assert sorted(h["action"] for h in log) == [
        "clause.created", "clause.labels_changed", "clause.updated",
    ]  # fmt: skip
    labels = next(h for h in log if h["action"] == "clause.labels_changed")
    assert labels["before"] == {"labels": ["cctv", "lift"]}
    assert labels["after"] == {"labels": ["lift"]} and labels["by"] == "admin@clauses.test"

    listed = (await api.get(BASE, params={**WHERE, "work_type": "lift"}, headers=admin)).json()
    assert [c["title"] for c in listed] == ["Second"]
    taken = await api.patch(url, json={"sort_order": 10}, headers=admin)
    assert taken.status_code == 409 and "place" in taken.json()["detail"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"locked": True}, "locked clause can't have blanks"),
        ({"text": "{weather}"}, "no field of the form fills: weather"),
        ({"text": "{cctv_cameras} cameras"}, "cctv_cameras"),  # only on the form of CCTV works
        ({"text": "a } b"}, "not part of a {blank}"),
        ({"section": "nowhere"}, "unknown section"),
        ({"labels": ["boats"]}, "unknown label: boats"),
        ({"labels": ["ei"], "match_all": True}, "at least two labels"),
    ],
)
async def test_a_wrong_clause_is_refused(
    api: httpx.AsyncClient, admin: dict[str, str], change: dict[str, Any], message: str
) -> None:
    refused = await api.post(BASE, json={**NEW, **change}, headers=admin)
    assert refused.status_code == 422 and message in refused.json()["detail"]
    clause = await make(api, admin)
    refused = await api.patch(f"{BASE}/{clause['id']}", json=change, headers=admin)
    assert refused.status_code == 422 and message in refused.json()["detail"]
    unchanged = (await api.get(BASE, params=WHERE, headers=admin)).json()
    assert unchanged[0]["text"] == NEW["text"] and not unchanged[0]["locked"]


async def test_a_blank_of_the_labelled_work_is_allowed(
    api: httpx.AsyncClient, admin: dict[str, str]
) -> None:
    await make(api, admin, text="{cctv_cameras} cameras", labels=["cctv"])


async def test_preview(api: httpx.AsyncClient, admin: dict[str, str]) -> None:
    await make(api, admin, title="All")
    await make(api, admin, title="Lift", labels=["lift"])
    await make(api, admin, title="Off", active=False)
    body = {**WHERE, "work_types": ["ei"]}
    shown = await api.post(f"{BASE}/preview", json=body, headers=admin)
    assert [c["title"] for c in shown.json()] == ["All"]
    shown = await api.post(f"{BASE}/preview", json={**body, "work_types": ["lift"]}, headers=admin)
    assert [c["title"] for c in shown.json()] == ["All", "Lift"]
    wrong = await api.post(f"{BASE}/preview", json={**body, "work_types": ["boats"]}, headers=admin)
    assert wrong.status_code == 422
    assert (await api.get(BASE, params={**WHERE, "format": "Z"}, headers=admin)).status_code == 404


async def test_a_master_can_be_imported_again(
    api: httpx.AsyncClient, admin: dict[str, str], db_session: AsyncSession
) -> None:
    report = await import_master(db_session, "south_mumbai", "A", CLAUSES)
    assert report.created == len(CLAUSES)
    await db_session.flush()
    again = await import_master(db_session, "south_mumbai", "A", CLAUSES)
    assert (again.created, again.updated, again.unchanged) == (0, 0, len(CLAUSES))

    clause = await db_session.scalar(select(Clause).where(Clause.title == "Cover page"))
    assert clause is not None
    changed = await api.patch(f"{BASE}/{clause.id}", json={"text": "Mine"}, headers=admin)
    assert changed.status_code == 200
    kept = await import_master(db_session, "south_mumbai", "A", CLAUSES)
    assert kept.kept == ["cover 10: Cover page"] and kept.updated == 0
    forced = await import_master(db_session, "south_mumbai", "A", CLAUSES, overwrite=True)
    assert forced.updated == 1
    await db_session.flush()
    assert "# GOVERNMENT OF MAHARASHTRA" in clause.text
    rows = await db_session.scalars(select(AuditLog).where(AuditLog.entity_id == clause.id))
    assert len(list(rows)) == 3
    fewer = await import_master(db_session, "south_mumbai", "A", CLAUSES[:-1])
    assert fewer.not_in_file == ["schedule_b 10: Schedule B"]
