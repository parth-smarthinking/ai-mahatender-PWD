"""Tender criteria: template, rupee thresholds (checked against the golden answers), editing
rules, and the lock once evaluation starts."""

from decimal import Decimal
from typing import Any

import httpx
import pytest
import yaml
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.template import CriteriaTemplate
from app.models import AuditLog, Tender, TenderStatus, UserRole
from tests.helpers import SAMPLE_TENDER, TENDER_BODY, auth, make_department, make_user

GOLDEN = yaml.safe_load(
    (SAMPLE_TENDER.parents[2] / "samples/expected/PWDE-2026-001.expected.yaml").read_text()
)


@pytest.fixture
async def ctx(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    pwd = await make_department(db_session, "PWD_ELECTRICAL")
    other = await make_department(db_session, "WATER")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, pwd)
    await make_user(db_session, "evaluator@pwd.test", UserRole.EVALUATOR, pwd)
    await make_user(db_session, "officer@water.test", UserRole.TENDER_OFFICER, other)
    officer = await auth(api, "officer@pwd.test")
    body = {**TENDER_BODY, "bid_submission_end": "2026-12-15T17:00:00+05:30"}
    tender = (await api.post("/api/v1/tenders", json=body, headers=officer)).json()
    return {
        "tender": tender,
        "url": f"/api/v1/tenders/{tender['id']}/criteria",
        "officer": officer,
        "evaluator": await auth(api, "evaluator@pwd.test"),
        "other": await auth(api, "officer@water.test"),
    }


async def apply(api: httpx.AsyncClient, ctx: dict[str, Any], **params: str) -> httpx.Response:
    return await api.post(f"{ctx['url']}/from-template", params=params, headers=ctx["officer"])


def by_code(criteria: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {c["code"]: c for c in criteria}


# --- template and thresholds -------------------------------------------------------------


async def test_template_gives_the_golden_thresholds(
    api: httpx.AsyncClient, ctx: dict[str, Any]
) -> None:
    response = await apply(api, ctx)
    assert response.status_code == 201, response.text
    c = by_code(response.json())
    assert list(c) == ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]

    golden = GOLDEN["bidders"]["B1"]["criteria"]
    assert (
        Decimal(c["C3"]["thresholds"]["min_average_turnover_inr"]) == golden["C3"]["required_min"]
    )
    c4 = c["C4"]["thresholds"]
    assert Decimal(c4["one_work_min_inr"]) == golden["C4"]["thresholds"]["one_work"]
    assert Decimal(c4["two_works_each_min_inr"]) == golden["C4"]["thresholds"]["two_works_each"]
    assert Decimal(c4["three_works_each_min_inr"]) == golden["C4"]["thresholds"]["three_works_each"]
    assert c4["completed_on_or_after"] == "2021-12-15"  # 5 years before bid end
    assert c["C1"]["thresholds"] == {"valid_on_or_after": "2026-12-15"}
    assert c["C5"]["thresholds"]["N_years"] == 1.0  # 12 months
    # defaults from the template are copied in, so each criterion stands on its own
    assert c["C3"]["params"] == {"turnover_years": 3, "percent_of_estimated_cost": 50}
    # rules still to be confirmed with the division are marked
    assert {k for k, v in c.items() if v["needs_verification"]} == {"C2", "C5", "C8"}


async def test_thresholds_follow_the_current_estimate(
    api: httpx.AsyncClient, ctx: dict[str, Any], db_session: AsyncSession
) -> None:
    await apply(api, ctx)
    tender = await db_session.get(Tender, ctx["tender"]["id"])
    assert tender is not None
    tender.estimated_cost = Decimal("20000000.00")  # officer corrects the estimate
    await db_session.flush()
    c = by_code((await api.get(ctx["url"], headers=ctx["officer"])).json())
    assert c["C3"]["thresholds"]["min_average_turnover_inr"] == "10000000.00"


async def test_missing_tender_dates_give_warnings_not_errors(
    api: httpx.AsyncClient, ctx: dict[str, Any], db_session: AsyncSession
) -> None:
    tender = await db_session.get(Tender, ctx["tender"]["id"])
    assert tender is not None
    tender.bid_submission_end = None
    tender.completion_months = None
    await db_session.flush()
    c = by_code((await apply(api, ctx)).json())
    assert "no bid end date" in c["C1"]["warnings"][0]
    assert "no completion period" in c["C5"]["warnings"][0]


async def test_applying_twice_needs_replace_and_is_audited(
    api: httpx.AsyncClient, ctx: dict[str, Any], db_session: AsyncSession
) -> None:
    await apply(api, ctx)
    assert (await apply(api, ctx)).status_code == 409
    assert (await apply(api, ctx, replace="true")).status_code == 201
    entries = list(
        await db_session.scalars(
            select(AuditLog).where(AuditLog.action == "criteria.template_applied")
        )
    )
    assert len(entries) == 2
    # both are written in the test's one transaction, so the database gives them in any order
    replaced = [entry.before for entry in entries if entry.before]
    assert replaced == [{"criteria": ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8"]}]


# --- editing -----------------------------------------------------------------------------


async def test_officer_edits_params_and_thresholds_update(
    api: httpx.AsyncClient, ctx: dict[str, Any], db_session: AsyncSession
) -> None:
    c3 = by_code((await apply(api, ctx)).json())["C3"]
    response = await api.patch(
        f"{ctx['url']}/{c3['id']}",
        json={"params": {"percent_of_estimated_cost": 40}},  # only what changes
        headers=ctx["officer"],
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["params"] == {"turnover_years": 3, "percent_of_estimated_cost": 40}  # merged
    assert updated["thresholds"]["min_average_turnover_inr"] == "5381800.00"
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "criterion.updated"))
    assert entry is not None and entry.before and entry.after
    assert entry.before["params"]["percent_of_estimated_cost"] == 50


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"percent_of_estimate_cost": 40}, "unknown parameter"),  # typo
        ({"percent_of_estimated_cost": 150}, "between 0 and 100"),
        ({"percent_of_estimated_cost": "fifty"}, "must be a number"),
    ],
)
async def test_bad_params_are_refused(
    api: httpx.AsyncClient, ctx: dict[str, Any], params: dict[str, Any], message: str
) -> None:
    c3 = by_code((await apply(api, ctx)).json())["C3"]
    response = await api.patch(
        f"{ctx['url']}/{c3['id']}", json={"params": params}, headers=ctx["officer"]
    )
    assert response.status_code == 422
    assert message in response.text


async def test_custom_criterion_is_judged_by_hand(
    api: httpx.AsyncClient, ctx: dict[str, Any]
) -> None:
    await apply(api, ctx)
    body = {"code": "C9", "title": "Site visit certificate from the Sub-Divisional Engineer"}
    created = await api.post(ctx["url"], json=body, headers=ctx["officer"])
    assert created.status_code == 201
    assert created.json()["method"] == "manual"
    assert created.json()["sort_order"] == 9
    assert (await api.post(ctx["url"], json=body, headers=ctx["officer"])).status_code == 409

    bad = {**body, "code": "C10", "evidence_doc_types": ["horoscope"]}
    assert (await api.post(ctx["url"], json=bad, headers=ctx["officer"])).status_code == 422


async def test_delete_is_audited(
    api: httpx.AsyncClient, ctx: dict[str, Any], db_session: AsyncSession
) -> None:
    c8 = by_code((await apply(api, ctx)).json())["C8"]
    assert (await api.delete(f"{ctx['url']}/{c8['id']}", headers=ctx["officer"])).status_code == 204
    entry = await db_session.scalar(select(AuditLog).where(AuditLog.action == "criterion.deleted"))
    assert entry is not None and entry.before and entry.before["code"] == "C8"


# --- who may change, and when ------------------------------------------------------------


async def test_criteria_are_locked_once_evaluation_starts(
    api: httpx.AsyncClient, ctx: dict[str, Any], db_session: AsyncSession
) -> None:
    c3 = by_code((await apply(api, ctx)).json())["C3"]
    tender = await db_session.get(Tender, ctx["tender"]["id"])
    assert tender is not None
    tender.status = TenderStatus.UNDER_EVALUATION
    await db_session.flush()

    officer = ctx["officer"]
    patch = await api.patch(f"{ctx['url']}/{c3['id']}", json={"title": "Changed"}, headers=officer)
    assert patch.status_code == 409
    assert (await apply(api, ctx, replace="true")).status_code == 409
    assert (await api.delete(f"{ctx['url']}/{c3['id']}", headers=officer)).status_code == 409
    assert (await api.get(ctx["url"], headers=officer)).status_code == 200  # reading still fine


async def test_evaluator_reads_other_department_sees_nothing(
    api: httpx.AsyncClient, ctx: dict[str, Any]
) -> None:
    c3 = by_code((await apply(api, ctx)).json())["C3"]
    assert (await api.get(ctx["url"], headers=ctx["evaluator"])).status_code == 200
    patch = await api.patch(
        f"{ctx['url']}/{c3['id']}", json={"title": "x y z"}, headers=ctx["evaluator"]
    )
    assert patch.status_code == 403
    assert (await api.get(ctx["url"], headers=ctx["other"])).status_code == 404


async def test_templates_are_listed(api: httpx.AsyncClient, ctx: dict[str, Any]) -> None:
    templates = (await api.get("/api/v1/criteria-templates", headers=ctx["officer"])).json()
    assert templates[0]["work_category"] == "pwd_electrical"
    assert len(templates[0]["criteria"]) == 8


# --- a broken template fails loudly ------------------------------------------------------


@pytest.mark.parametrize(
    ("criterion", "message"),
    [
        ({"check": "horoscope_match"}, "unknown check"),
        ({"evidence": ["horoscope"]}, "unknown evidence"),
        ({"params": {"percent_of_estimated_cost": 500}}, "between 0 and 100"),
    ],
)
def test_broken_template_is_rejected(criterion: dict[str, Any], message: str) -> None:
    base = {
        "code": "C3",
        "check": "average_turnover",
        "title": "Turnover",
        "method": "rule",
        "params": {"percent_of_estimated_cost": 50},
    }
    with pytest.raises(ValidationError, match=message):
        CriteriaTemplate.model_validate(
            {"work_category": "x", "version": 1, "criteria": [{**base, **criterion}]}
        )
