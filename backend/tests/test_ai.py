"""Document AI: page reading, schemas from YAML, classification + extraction, and the job.

The model is always faked here (FakeLLM): fast, free, and the same answer every run. The
real model is tried separately with `make ai-eval` on the synthetic samples.
"""

import asyncio
import hashlib
import io
import uuid
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.criteria.doc_types import extraction_schema, load_document_types, value_schema
from app.infrastructure.ai.llm import FakeLLM, Image, Text
from app.infrastructure.storage.s3 import Storage
from app.models import Document, DocumentStatus, Job, JobStatus, Tender, UserRole
from app.modules.jobs.service import new_job
from app.pipelines.extract import extract_document
from app.pipelines.pages import read_pages
from app.workers.runner import run_job
from tests.conftest import RecordingQueue
from tests.helpers import NIT_PDF, SAMPLE_TENDER, SCANNED_LICENCE, auth, make_department, make_user

TYPES = load_document_types()
B2_TURNOVER = SAMPLE_TENDER / "bidders/B2_ganesh/06_turnover_ca_certificate.pdf"
Factory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


def field(value: Any, confidence: float = 0.95, page: int = 1) -> dict[str, Any]:
    return {"value": value, "page": page, "quote": str(value), "confidence": confidence}


def turnover_answers(confidence: float = 0.95) -> dict[str, dict[str, Any]]:
    """What a good model answer for B2's CA certificate looks like."""
    return {
        "classify_document": {
            "doc_type": "turnover_ca_certificate",
            "confidence": 0.97,
            "reason": "Certificate of annual turnover signed by a CA",
        },
        "extract_turnover_ca_certificate": {
            "fields": {
                "firm_name": field("Ganesh Power Works"),
                "turnover_by_fy": field(
                    [
                        {"fy": "2023-24", "amount_inr": 5200000},
                        {"fy": "2024-25", "amount_inr": 5800000},
                        {"fy": "2025-26", "amount_inr": 6400000},
                    ],
                    confidence=confidence,
                ),
                "ca_name": field("CA S. R. Kale"),
                "ca_membership_no": field("1XXXX9"),
                "udin": field("26100002SPECIMEN"),
                "certificate_date": field("2026-10-20"),
            },
            "issues": [],
        },
    }


# --- pages -------------------------------------------------------------------------------


def test_typed_pages_become_text_and_scans_become_images() -> None:
    typed = read_pages(NIT_PDF.read_bytes(), "application/pdf", max_pages=8)
    assert typed and all(p.source == "text" for p in typed)

    scanned = read_pages(SCANNED_LICENCE.read_bytes(), "application/pdf", max_pages=8)
    assert [p.source for p in scanned] == ["image"]
    assert scanned[0].png is not None and scanned[0].png.startswith(b"\x89PNG")


def test_page_limit_controls_cost() -> None:
    assert len(read_pages(NIT_PDF.read_bytes(), "application/pdf", max_pages=1)) == 1


# --- schemas built from document_types.yaml ------------------------------------------------


def test_every_document_type_builds_a_strict_schema() -> None:
    def check(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for child in node.values():
                check(child)
        elif isinstance(node, list):
            for child in node:
                check(child)

    assert len(TYPES) == 11
    for doc_type in TYPES.values():
        check(extraction_schema(doc_type))


def test_map_and_list_field_types() -> None:
    turnover = value_schema("map[fy -> amount_inr]")
    assert turnover["items"]["properties"] == {
        "fy": {"type": ["string", "null"]},
        "amount_inr": {"type": ["number", "null"]},  # *_inr means rupees
    }
    works = value_schema("list[{name, balance_value_inr, completion_due}]")
    assert set(works["items"]["properties"]) == {"name", "balance_value_inr", "completion_due"}
    with pytest.raises(ValueError, match="unknown field type"):
        value_schema("matrix")


# --- classify + extract ------------------------------------------------------------------


async def run_extract(llm: FakeLLM, label: str | None = None, hard: str | None = None) -> Any:
    pages = read_pages(B2_TURNOVER.read_bytes(), "application/pdf", max_pages=8)
    return await extract_document(
        llm, pages, TYPES, label=label, low_confidence=0.6, hard_model=hard
    )


async def test_extraction_with_evidence() -> None:
    llm = FakeLLM(answers=turnover_answers())
    result = await run_extract(llm)

    assert result.doc_type == "turnover_ca_certificate"
    turnover = result.fields["turnover_by_fy"]
    # rows from the model are turned back into a plain dict
    assert turnover["value"] == {"2023-24": 5200000, "2024-25": 5800000, "2025-26": 6400000}
    assert turnover["page"] == 1
    assert result.low_confidence_fields == []
    # the document text really reached the model, and was marked as page 1
    sent = llm.calls[1]["content"]
    assert any(isinstance(c, Text) and "Page 1" in c.text and "58,00,000" in c.text for c in sent)


async def test_scans_are_sent_as_images() -> None:
    llm = FakeLLM(
        answers={"classify_document": {"doc_type": "other", "confidence": 0.9, "reason": "test"}}
    )
    pages = read_pages(SCANNED_LICENCE.read_bytes(), "application/pdf", max_pages=8)
    await extract_document(llm, pages, TYPES, label=None, low_confidence=0.6, hard_model=None)
    assert any(isinstance(c, Image) for c in llm.calls[0]["content"])


async def test_mislabelled_upload_is_reported() -> None:
    result = await run_extract(FakeLLM(answers=turnover_answers()), label="pan_details")
    assert result.doc_type == "turnover_ca_certificate"  # the confident classifier wins
    assert "uploaded as 'pan_details' but looks like 'turnover_ca_certificate'" in result.issues


async def test_low_confidence_retries_with_the_bigger_model_and_is_flagged() -> None:
    answers = turnover_answers(confidence=0.3)
    unsure = answers["extract_turnover_ca_certificate"]["fields"]["turnover_by_fy"]
    answers["recheck_turnover_ca_certificate"] = {
        "fields": {"turnover_by_fy": unsure},
        "issues": [],
    }
    llm = FakeLLM(answers=answers)
    result = await run_extract(llm, hard="big-model")

    assert [c["model"] for c in llm.calls] == [None, None, "big-model"]  # one retry only
    assert result.low_confidence_fields == ["turnover_by_fy"]  # still unsure: flagged


async def test_code_checks_identifier_formats() -> None:
    llm = FakeLLM(
        answers={
            "classify_document": {"doc_type": "pan_details", "confidence": 0.9, "reason": "PAN"},
            "extract_pan_details": {
                "fields": {"pan": field("ABC123"), "name": field("Ganesh Power Works")},
                "issues": [],
            },
        }
    )
    result = await run_extract(llm)
    assert "pan 'ABC123' does not have the expected format" in result.issues


# --- the background job ------------------------------------------------------------------


async def stored(session: AsyncSession, storage: Storage, data: bytes) -> tuple[Document, Job]:
    department = await make_department(session, f"D{uuid.uuid4().hex[:6]}")
    tender = Tender(
        department_id=department.id,
        reference_no=f"T-{uuid.uuid4().hex[:8]}",
        title="t",
        work_category="pwd_electrical",
        estimated_cost=1,
    )
    session.add(tender)
    await session.flush()
    key = f"tests/{uuid.uuid4()}.pdf"
    storage.put(key, io.BytesIO(data), "application/pdf")
    document = Document(
        tender_id=tender.id,
        original_filename="f.pdf",
        storage_key=key,
        content_type="application/pdf",
        size_bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )
    session.add(document)
    await session.flush()
    job = new_job(session, "document.extract", {"document_id": str(document.id)})
    await session.flush()
    return document, job


async def test_extract_job_saves_facts_on_the_document(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    llm = FakeLLM(answers=turnover_answers())

    status = await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm)

    assert status is JobStatus.SUCCEEDED
    assert document.status is DocumentStatus.PROCESSED
    assert document.doc_type == "turnover_ca_certificate"  # filled in from the classifier
    assert document.extracted["fields"]["turnover_by_fy"]["value"]["2024-25"] == 5800000
    assert document.extracted["pages"] == [{"number": 1, "source": "text"}]
    assert document.quality["ai_status"] == "done"


async def test_extract_job_is_skipped_when_ai_is_disabled(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    document.quality = {"readable": True, "ai_status": "queued"}
    await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm=None)
    assert job.status is JobStatus.SUCCEEDED
    assert job.result == {"skipped": "AI is off for this file"}
    assert document.extracted == {}
    assert document.quality == {"readable": True, "ai_status": "skipped"}


async def test_model_failure_fails_the_job(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    llm = FakeLLM(answers={})  # behaves like a refusal / unusable answer

    assert await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm) is (
        JobStatus.FAILED
    )
    failed = await db_session.get(Job, job.id)
    assert failed is not None and failed.error and "LLMError" in failed.error
    await db_session.refresh(document)
    assert document.quality["ai_status"] == "failed"


# --- safety setting ----------------------------------------------------------------------


def test_production_needs_approval_for_an_external_ai_provider() -> None:
    strong = "x" * 40
    with pytest.raises(ValidationError, match="AI_EXTERNAL_PROVIDER_APPROVED"):
        Settings(
            _env_file=None,
            environment="production",
            jwt_secret_key=strong,  # type: ignore[call-arg]
            ai_provider="openai",
        )
    approved = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key=strong,  # type: ignore[call-arg]
        ai_provider="openai",
        ai_external_provider_approved=True,
    )
    assert approved.ai_provider == "openai"


async def test_pages_can_be_read_from_many_threads_at_once() -> None:
    """pdfium is not thread-safe; without the lock in pages.py this crashes the process."""
    files = sorted((SAMPLE_TENDER / "bidders/B2_ganesh").glob("*.pdf"))
    results = await asyncio.gather(
        *(asyncio.to_thread(read_pages, f.read_bytes(), "application/pdf", 8) for f in files)
    )
    assert all(results)


async def test_document_api_returns_the_extracted_facts(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: Factory,
    test_storage: Storage,
) -> None:
    document, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    await run_job(
        job.id, session_factory, test_storage, RecordingQueue(), FakeLLM(turnover_answers())
    )
    await make_user(db_session, "admin@pwd.test", UserRole.ADMIN)

    response = await api.get(
        f"/api/v1/documents/{document.id}", headers=await auth(api, "admin@pwd.test")
    )
    assert response.status_code == 200
    extracted = response.json()["extracted"]
    assert extracted["doc_type"] == "turnover_ca_certificate"
    assert extracted["fields"]["turnover_by_fy"]["value"]["2025-26"] == 6400000
