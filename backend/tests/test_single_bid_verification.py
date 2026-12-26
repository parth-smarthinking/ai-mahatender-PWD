import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts, DocFacts
from app.criteria.verification import verify
from app.infrastructure.storage.s3 import Storage
from app.models import Criterion, JobStatus, ResultStatus, UserRole
from app.workers.runner import SessionFactory, run_job
from tests.conftest import RecordingQueue
from tests.helpers import NIT_PDF, TENDER_BODY, auth, make_department, make_user


@pytest.mark.parametrize(
    ("works", "expected"),
    [
        ([("A", "800"), ("B", "100")], ResultStatus.MET),
        ([("A", "500"), ("B", "500")], ResultStatus.MET),
        ([("A", "400"), ("B", "400"), ("C", "400")], ResultStatus.MET),
        ([("A", "799.99")], ResultStatus.NOT_MET),
        ([("A", "500"), ("a", "500")], ResultStatus.NOT_MET),
        ([("A", "400"), ("B", "400"), ("C", "399.99")], ResultStatus.NOT_MET),
        ([("old", "900")], ResultStatus.NOT_MET),
    ],
)
def test_distinct_work_routes(works: list[tuple[str, str]], expected: ResultStatus) -> None:
    criterion = Criterion(
        check="verified_experience",
        params={
            "one_work_percent": 80,
            "two_works_percent": 50,
            "three_works_percent": 40,
            "similar_work_lookback_years": 5,
        },
    )
    documents = [
        DocFacts(
            str(i),
            f"{i}.pdf",
            "work_completion_certificate",
            {
                key: {"value": value, "page": 2}
                for key, value in {
                    "qualifying_work": True,
                    "name_of_work": ref,
                    "work_reference": ref,
                    "completed_value_inr": amount,
                    "completion_date": "2020-01-01" if ref == "old" else "2024-01-01",
                }.items()
            },
            read=True,
        )
        for i, (ref, amount) in enumerate(works)
    ]
    tender = TenderFacts(Decimal("1000"), date(2026, 11, 27), 3)
    result = verify(criterion, tender, BidFacts("Contractor", None, documents), complete=True)
    assert result.status is expected
    assert {e["page"] for e in result.evidence} == {2}


async def test_verify_one_bid_against_a_confirmed_checklist(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
) -> None:
    department = await make_department(db_session, "PWD_SINGLE")
    await make_user(db_session, "single@pwd.test", UserRole.TENDER_OFFICER, department)
    await make_user(db_session, "review@pwd.test", UserRole.EVALUATOR, department)
    officer = await auth(api, "single@pwd.test")
    evaluator = await auth(api, "review@pwd.test")
    tender = await api.post(
        "/api/v1/tenders",
        headers=officer,
        json={
            **TENDER_BODY,
            "bid_submission_end": "2026-11-27T15:00:00+05:30",
        },
    )
    tender.raise_for_status()
    base = f"/api/v1/tenders/{tender.json()['id']}"

    async def upload(target: str, kind: str) -> dict[str, Any]:
        response = await api.post(
            f"{target}/documents",
            headers=officer,
            data={"doc_type": kind},
            files={"file": (f"{kind}.pdf", NIT_PDF.read_bytes(), "application/pdf")},
        )
        response.raise_for_status()
        return dict(response.json())

    async def inspect(job: dict[str, Any], *, bid_file: bool = False) -> dict[str, Any]:
        followups = RecordingQueue()
        assert (
            await run_job(
                uuid.UUID(job["job_id"]),
                session_factory,
                test_storage,
                followups,
            )
            is JobStatus.SUCCEEDED
        )
        if bid_file:
            assert not followups.job_ids
        return dict(job["document"])

    await inspect(await upload(base, "nit"))
    dtp = await inspect(await upload(base, "dtp"))
    for code, check, params, types in [
        ("R1", "required_documents", {}, ["gst_registration_certificate"]),
        (
            "R2",
            "earnest_money",
            {"required_amount": 38100, "exemption_allowed": "yes"},
            ["emd_receipt", "emd_exemption"],
        ),
        ("R3", "tender_fee", {"required_amount": 0}, ["tender_fee_receipt"]),
    ]:
        criterion = await api.post(
            f"{base}/criteria",
            headers=officer,
            json={
                "code": code,
                "title": f"Check {code}",
                "check": check,
                "params": params,
                "evidence_doc_types": types,
                "clause": {"document_id": dtp["id"], "page": 1, "reference": "Appendix I"},
            },
        )
        criterion.raise_for_status()
    assert (await api.post(f"{base}/evaluation/start", headers=officer)).status_code == 409
    confirmed = (
        (await api.post(f"{base}/criteria/confirm", headers=officer)).raise_for_status().json()
    )
    assert (await api.post(f"{base}/criteria/confirm", headers=officer)).json() == confirmed
    first = await api.post(
        f"{base}/bids",
        headers=officer,
        json={
            "official_bid_id": "BID-101",
            "company": {"name": "First Electricals"},
        },
    )
    first.raise_for_status()
    second = await api.post(
        f"{base}/bids",
        headers=officer,
        json={
            "official_bid_id": "BID-102",
            "company": {"name": "Second Electricals"},
        },
    )
    second.raise_for_status()
    duplicate = await api.post(
        f"{base}/bids",
        headers=officer,
        json={
            "official_bid_id": "BID-101",
            "company": {"name": "Different company"},
        },
    )
    assert duplicate.status_code == 409
    first_base = f"{base}/bids/{first.json()['id']}"
    second_base = f"{base}/bids/{second.json()['id']}"
    evaluation = f"{first_base}/evaluation"
    args = {"headers": officer, "json": {"documents_complete": True}}
    assert (await api.post(f"{evaluation}/run", headers=evaluator, json={})).status_code == 403
    empty = await api.post(f"{evaluation}/run", **args)
    assert empty.status_code == 409 and "Upload at least one" in empty.json()["detail"]
    pending_job = await upload(first_base, "technical_other")
    pending = await api.post(f"{evaluation}/run", **args)
    assert pending.status_code == 409 and "finish checking" in pending.json()["detail"]
    await inspect(pending_job, bid_file=True)
    incomplete = await api.post(
        f"{evaluation}/run",
        headers=officer,
        json={"documents_complete": False},
    )
    assert incomplete.status_code == 409 and "finished uploading" in incomplete.json()["detail"]
    assert (await api.get(evaluation, headers=officer)).json()["results"] == []
    absent = (await api.post(f"{evaluation}/run", **args)).raise_for_status().json()
    assert absent["failing"] == ["R1", "R2"]

    for kind, facts in [
        ("gst_registration_certificate", {}),
        ("emd_exemption", {"exemption_verified": True}),
    ]:
        doc = await inspect(await upload(first_base, kind), bid_file=True)
        response = await api.put(
            f"{first_base}/documents/{doc['id']}/facts",
            headers=officer,
            json={"page": 1, **facts},
        )
        response.raise_for_status()
    assert (await api.post(f"{evaluation}/finalize", headers=officer)).status_code == 409
    verified = (await api.post(f"{evaluation}/run", **args)).raise_for_status().json()
    assert [r["system_status"] for r in verified["results"]] == ["MET", "MET", "NOT_APPLICABLE"]
    assert verified["results"][1]["evidence"][0]["page"] == 1
    opened = (await api.get(f"{evaluation}", headers=officer)).raise_for_status().json()
    values = {e["field"]: e["value"] for r in opened["results"] for e in r["evidence"]}
    assert values["reviewed_document"] is True and set(values) > {"reviewed_document"}
    assert None not in values.values()  # each checked value is shown beside its page
    assert verified["results"][1]["clause"]["document_id"] == dtp["id"]
    (await api.post(f"{evaluation}/accept-all", headers=officer, json={})).raise_for_status()
    assert (await api.post(f"{evaluation}/finalize", headers=officer)).json()["bid_status"] == (
        "qualified"
    )
    untouched = (await api.get(f"{second_base}/evaluation", headers=officer)).json()
    assert untouched["bid_status"] == "submitted" and untouched["results"] == []
    assert (await api.get(base, headers=officer)).json()["status"] == "draft"

    await inspect(await upload(base, "corrigendum"))
    assert not (await api.get(f"{base}/criteria/checklist", headers=officer)).json()[
        "sources_current"
    ]
    assert (await api.post(f"{evaluation}/run", **args)).status_code == 409
    new = (await api.post(f"{base}/criteria/confirm", headers=officer)).raise_for_status().json()
    assert new["version"] == 2 and new["id"] != confirmed["id"]
    assert (await api.get(evaluation, headers=officer)).json()["results"] == []
    rerun = (await api.post(f"{evaluation}/run", **args)).raise_for_status().json()
    assert rerun["checklist_version"] == 2
    assert all(row["officer_status"] is None for row in rerun["results"])
