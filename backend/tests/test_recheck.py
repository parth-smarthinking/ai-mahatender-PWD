"""Plan step 2.5: the stronger model reads again only the fields the first reading was unsure
of, only on the pages where they were found."""

from typing import Any

from app.criteria.doc_types import load_document_types
from app.infrastructure.ai.llm import FakeLLM, Image, Text
from app.infrastructure.ai.usage import step_of
from app.pipelines.extract import extract_document
from app.pipelines.pages import Page
from tests.test_skip_pages import picture

TYPES = load_document_types()
KIND = "turnover_ca_certificate"
ROWS = [{"fy": "2024-25", "amount_inr": 5800000}]


def fact(value: Any, confidence: float, page: int | None) -> dict[str, Any]:
    return {"value": value, "page": page, "quote": None, "confidence": confidence}


def first_reading(**changed: dict[str, Any]) -> dict[str, Any]:
    fields = {f.name: fact("x", 0.95, 1) for f in TYPES[KIND].fields}
    return {"fields": {**fields, **changed}, "issues": []}


def pages() -> list[Page]:
    return [Page(1, "Certificate of turnover " * 5), Page(2, None, picture("annexure")),
            Page(3, "Signed CA " * 5)]  # fmt: skip


async def read(llm: FakeLLM) -> Any:
    return await extract_document(
        llm, pages(), TYPES, label=KIND, low_confidence=0.6, hard_model="big", force_label=True
    )


async def test_only_the_unsure_field_is_read_again_on_its_page() -> None:
    llm = FakeLLM(
        answers={
            f"extract_{KIND}": first_reading(turnover_by_fy=fact(ROWS, 0.4, 2)),
            f"recheck_{KIND}": {"fields": {"turnover_by_fy": fact(ROWS, 0.9, 2)}, "issues": []},
        }
    )
    result = await read(llm)
    first, second = llm.calls
    assert first["model"] is None and second["model"] == "big"
    assert list(second["schema"]["properties"]["fields"]["properties"]) == ["turnover_by_fy"]
    texts = [c.text for c in second["content"] if isinstance(c, Text)]
    assert any("Page 2" in t for t in texts) and not any("Page 1" in t for t in texts)
    assert any(isinstance(c, Image) for c in second["content"])  # the scanned page itself
    assert result.fields["turnover_by_fy"]["confidence"] == 0.9
    assert result.fields["turnover_by_fy"]["value"] == {"2024-25": 5800000}  # rows -> dict
    assert result.low_confidence_fields == []
    assert result.models == ["fake", "big"]


async def test_a_worse_second_answer_does_not_replace_the_first() -> None:
    llm = FakeLLM(
        answers={
            f"extract_{KIND}": first_reading(udin=fact("26AB", 0.5, 3)),
            f"recheck_{KIND}": {"fields": {"udin": fact(None, 0, None)}, "issues": []},
        }
    )
    result = await read(llm)
    assert result.fields["udin"]["value"] == "26AB"
    assert result.low_confidence_fields == ["udin"]  # still unsure: the officer checks it


async def test_nothing_is_read_again_without_a_value_or_with_no_doubt() -> None:
    missing = FakeLLM(answers={f"extract_{KIND}": first_reading(udin=fact(None, 0, None))})
    result = await read(missing)
    assert len(missing.calls) == 1 and result.low_confidence_fields == ["udin"]
    sure = FakeLLM(answers={f"extract_{KIND}": first_reading()})
    await read(sure)
    assert len(sure.calls) == 1


async def test_a_failed_second_reading_keeps_the_first() -> None:
    llm = FakeLLM(answers={f"extract_{KIND}": first_reading(udin=fact("26AB", 0.5, 3))})
    result = await read(llm)  # FakeLLM has no answer for the recheck: the call fails
    assert len(llm.calls) == 2
    assert result.fields["udin"]["value"] == "26AB"


def test_its_cost_is_shown_as_its_own_step() -> None:
    assert step_of(f"recheck_{KIND}") == "recheck"
