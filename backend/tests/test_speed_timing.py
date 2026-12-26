"""Measuring where the time goes (speed plan, step 1): call seconds, job timings, split check."""

from datetime import UTC, datetime, timedelta
from typing import Any

from app.diagnostics.evaluate_pipeline import _mean_usage
from app.diagnostics.speed_test import split_check
from app.diagnostics.timing_report import FIND, INSPECT, READ, Timed, by_kind, report, uploads
from app.infrastructure.ai.llm import Content, LLMResult, Transcript
from app.infrastructure.ai.usage import UsageMeter, add_usage
from app.models import Document
from app.pipelines.pages import _to_png

T0 = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def job(kind: str, document: str, created: float, started: float, finished: float) -> Timed:
    return Timed(kind, document, at(created), at(started), at(finished), True, {"extract": 2.0})


class Answers:
    async def complete_json(self, **_: Any) -> LLMResult:
        return LLMResult(data={}, model="gpt-5-mini", input_tokens=10, output_tokens=5)

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        raise NotImplementedError


async def test_every_call_is_timed_per_step() -> None:
    meter = UsageMeter(Answers())
    content: list[Content] = []
    for name in ("find_document_pages", "extract_pan_details"):
        await meter.complete_json(system="", content=content, schema_name=name, schema={})
    summary = meter.summary()
    assert set(summary["steps"]) == {"find_parts", "extract"}
    assert all(isinstance(s["seconds"], float) for s in summary["steps"].values())
    total: dict[str, Any] = {}
    add_usage(total, {"calls": 1, "seconds": 2.25, "models": {}})
    add_usage(total, {"calls": 1, "seconds": 1.5, "models": {}})
    add_usage(total, {"calls": 1, "models": {}})  # recorded before calls were timed
    assert total["seconds"] == 3.75 and total["calls"] == 3


def test_repeated_runs_average_the_seconds_too() -> None:
    step = {"calls": 2, "seconds": 10.0, "models": {"m": {"calls": 2, "seconds": 10.0}}}
    other = {"calls": 4, "seconds": 20.0, "models": {"m": {"calls": 4, "seconds": 20.0}}}
    mean = _mean_usage([{"extract": step}, {"extract": other}])
    assert mean["extract"]["seconds"] == 15.0 and mean["extract"]["calls"] == 3


def test_a_file_is_timed_from_upload_to_its_last_document_read() -> None:
    jobs = [
        job(INSPECT, "file", 0, 1, 1.5),
        job(FIND, "file", 1.5, 2, 30),
        job(READ, "part-1", 30, 30.5, 36),
        job(READ, "part-2", 30, 33, 40),  # waited 3 s for a free slot
        job("bid.check", "other", 0, 0, 1),
    ]
    (row,) = uploads(jobs, {"part-1": "file", "part-2": "file"})
    assert row["total"] == 40 and row["labelling"] == 28.5 and row["reading"] == 10
    assert row["reading_jobs"] == 2 and row["reading_wait"] == 3
    assert row["ai_seconds"] == {"extract": 8.0}  # 2 s in each of the 4 jobs of this file
    kinds = by_kind(jobs)
    assert kinds[READ]["wait"] == [0.5, 3.0] and kinds[READ]["run"] == [5.5, 7.0]
    assert "upload -> ready" in report(jobs, {"part-1": "file", "part-2": "file"}, 1)


def test_a_file_still_being_read_is_left_out() -> None:
    reading = Timed(READ, "part-1", at(30), at(31), None, False, {})
    jobs = [job(INSPECT, "file", 0, 1, 1.5), job(FIND, "file", 1.5, 2, 30), reading]
    assert uploads(jobs, {"part-1": "file"}) == []


def test_a_typed_file_read_without_labelling_is_timed_too() -> None:
    """The officer chose the type at upload: inspect, then reading, no labelling."""
    (row,) = uploads([job(INSPECT, "f", 0, 0, 1), job(READ, "f", 1, 1, 9)], {})
    assert row["total"] == 9 and row["labelling"] == 0 and row["reading"] == 8


def test_the_split_check_names_missed_and_wrong_documents() -> None:
    file = Document(
        quality={
            "found_parts": [
                {"doc_type": "pan_details", "page_from": 5, "page_to": 5},
                {"doc_type": "technical_other", "page_from": 9, "page_to": 12},
            ]
        }
    )
    golden = {
        "documents": [
            {"file": "05_pan_details.pdf", "page": 5},
            {"file": "06_turnover_ca_certificate.pdf", "page": 10},
            {"file": "08_bid_capacity_statement.pdf", "page": 20},
        ]
    }
    lines = split_check(golden, file)
    assert lines[0].startswith("  ok") and "pan_details" in lines[0]
    assert lines[1].startswith("  WRONG") and "technical_other pages 9-12" in lines[1]
    assert lines[2].startswith("  MISSED")


def test_pictures_keep_every_pixel() -> None:
    """PNG is written without optimize=True now: faster, and still exactly the same picture."""
    import io

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(image).text((20, 20), "Turnover Rs. 1,05,00,000", fill="black")
    back = Image.open(io.BytesIO(_to_png(image))).convert("RGB")
    assert back.tobytes() == image.tobytes()
