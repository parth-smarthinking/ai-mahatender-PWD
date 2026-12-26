"""AI usage recording (app/infrastructure/ai/usage.py, the job runner) and its report
(app/diagnostics/usage_report.py)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.diagnostics.usage_report import add_up, collect, report
from app.infrastructure.ai.llm import Content, FakeLLM, LLMResult, Text, Transcript
from app.infrastructure.ai.usage import UsageMeter, add_usage, estimate, price, step_of
from app.infrastructure.storage.s3 import Storage
from app.models import Job, JobStatus, Tender
from app.workers.runner import run_job
from tests.conftest import RecordingQueue
from tests.test_ai import B2_TURNOVER, Factory, stored, turnover_answers


@dataclass
class Billed:
    """Answers every call with fixed token counts, as the OpenAI client reports them."""

    model: str = "gpt-5-mini-2025-08-07"

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        return LLMResult(
            data={},
            model=model or self.model,
            input_tokens=10_000,
            output_tokens=2_000,
            cached_tokens=4_000,
            reasoning_tokens=1_500,
        )

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        return Transcript(text="", model="whisper")


async def ask(meter: UsageMeter, schema_name: str, model: str | None = None) -> None:
    await meter.complete_json(
        system="", content=[Text("x")], schema_name=schema_name, schema={}, model=model
    )


def test_prices_and_steps() -> None:
    assert price("gpt-5-mini-2025-08-07", 1_000_000, 0, 0) == pytest.approx(0.25)
    assert price("gpt-5-2025-08-07", 0, 0, 1_000_000) == pytest.approx(10.0)
    # cached input is charged at the cached rate: 1M cached of 1M input = $0.025, not $0.25
    assert price("gpt-5-mini", 1_000_000, 1_000_000, 0) == pytest.approx(0.025)
    assert price("gpt-5-mini", 100, 500, 0) == price("gpt-5-mini", 100, 100, 0)  # capped
    assert price("some-other-model", 1, 0, 1) is None
    assert step_of("extract_pan_details") == "extract"
    assert step_of("classify_document") == "extract"
    assert step_of("find_document_pages") == "find_parts"
    assert step_of("something_new") == "something_new"


async def test_the_meter_counts_tokens_per_step_and_model() -> None:
    meter = UsageMeter(Billed())
    await ask(meter, "find_document_pages")
    await ask(meter, "extract_pan_details")
    await ask(meter, "extract_pan_details", model="gpt-5")
    await meter.transcribe(audio=b"", filename="a.webm")

    summary = meter.summary()
    assert meter.calls == 4
    assert summary["calls"] == 3 and summary["transcriptions"] == 1
    assert summary["input_tokens"] == 30_000 and summary["cached_input_tokens"] == 12_000
    assert summary["output_tokens"] == 6_000 and summary["reasoning_tokens"] == 4_500
    assert summary["steps"]["extract"]["calls"] == 2
    assert set(summary["steps"]["extract"]["models"]) == {"gpt-5", "gpt-5-mini-2025-08-07"}
    assert summary["models"]["gpt-5"]["calls"] == 1

    # each step priced from its own models: the gpt-5 call costs more
    extract = estimate(summary["steps"]["extract"])
    find_parts = estimate(summary["steps"]["find_parts"])
    assert extract is not None and find_parts is not None
    assert estimate(summary) == pytest.approx(extract + find_parts)
    mini = (6_000 * 0.25 + 4_000 * 0.025 + 2_000 * 2.0) / 1_000_000
    assert find_parts == pytest.approx(mini)


def test_estimate_is_unknown_for_a_model_without_a_price() -> None:
    usage = {"models": {"mystery": {"input_tokens": 1, "output_tokens": 1}}}
    assert estimate(usage) is None
    assert estimate({}) is None


async def test_a_job_keeps_its_ai_usage(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    _, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    llm = FakeLLM(answers=turnover_answers())

    assert await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm) is (
        JobStatus.SUCCEEDED
    )
    usage = (job.result or {})["ai_usage"]
    assert usage["calls"] == len(llm.calls) >= 2
    assert set(usage["steps"]) == {"extract"}


async def test_a_failed_job_keeps_the_usage_it_paid_for(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    _, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    # the classification is answered (and paid for), the extraction then fails
    llm = FakeLLM(answers={"classify_document": turnover_answers()["classify_document"]})

    assert await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm) is (
        JobStatus.FAILED
    )
    failed = await db_session.get(Job, job.id)
    assert failed is not None and failed.result is not None
    assert failed.result["ai_usage"]["calls"] == 1


async def test_no_usage_when_ai_is_off(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    _, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    await run_job(job.id, session_factory, test_storage, RecordingQueue(), llm=None)
    assert "ai_usage" not in (job.result or {})


async def test_the_report_adds_up_kinds_steps_and_tenders() -> None:
    meter = UsageMeter(Billed())
    await ask(meter, "find_document_pages")
    await ask(meter, "match_requirements")
    one = meter.summary()
    rows = [
        ("bid.check", one, "PWDE-2026-001"),
        ("bid.check", one, "PWDE-2026-001"),
        ("document.extract", one, None),
    ]
    data = add_up(rows)
    assert data["totals"]["jobs"] == 3 and data["totals"]["calls"] == 6
    assert data["kinds"]["bid.check"]["jobs"] == 2
    assert data["tenders"]["PWDE-2026-001"]["calls"] == 4
    assert data["tenders"]["(no tender)"]["jobs"] == 1
    assert data["steps"]["match"]["calls"] == 3
    total = estimate(data["totals"])
    assert total == pytest.approx(3 * (estimate(one) or 0))

    text = report(data, 30)
    assert "bid.check" in text and "PWDE-2026-001" in text and "TOTAL" in text
    assert "40%" in text  # share of input that was cached
    assert report(add_up([]), 7).startswith("No AI usage")


def test_adding_usage_keeps_per_model_tokens() -> None:
    into: dict[str, Any] = {}
    add_usage(into, {"calls": 1, "models": {"m": {"calls": 1, "input_tokens": 5}}})
    add_usage(into, {"calls": 2, "models": {"m": {"calls": 2, "input_tokens": 7}}})
    assert into["calls"] == 3 and into["models"]["m"]["input_tokens"] == 12


async def test_the_report_finds_each_jobs_tender(
    db_session: AsyncSession, session_factory: Factory, test_storage: Storage
) -> None:
    document, job = await stored(db_session, test_storage, B2_TURNOVER.read_bytes())
    await run_job(
        job.id, session_factory, test_storage, RecordingQueue(), FakeLLM(turnover_answers())
    )
    tender = await db_session.get(Tender, document.tender_id)
    assert tender is not None

    data = await collect(db_session, datetime.now(UTC) - timedelta(days=1))
    assert data["totals"]["jobs"] == 1
    assert data["kinds"]["document.extract"]["jobs"] == 1
    assert list(data["tenders"]) == [tender.reference_no]
