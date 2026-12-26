"""Plan step 2.3: a document is not cut in two where it runs across the edge of a batch
(page 8 -> 9: the first page of a batch is labelled without its page before), nor where an
annexure with its own heading looks like a new document. Where "first page?" decides the split
the AI is asked again, with the page before given as text."""

from dataclasses import dataclass, field
from typing import Any

from app.infrastructure.ai.llm import Content, LLMError, LLMResult, Text, Transcript
from app.infrastructure.ai.usage import step_of
from app.pipelines.find_parts import OTHER, PAGES_PER_CALL, find_parts
from app.pipelines.pages import Page
from tests.test_skip_pages import picture

TYPES = {"work_completion_certificate": "work completion", "pan_details": "PAN card"}
WORK = "work_completion_certificate"
# Pages 1-7 one PAN document; 8-10 work completion pages, 8 | 9 is the edge of a batch.
EDGE = {n: "pan_details" if n < 8 else WORK for n in range(1, 11)}
PAN_ONE = set(range(2, 8))


@dataclass
class Script:
    """Labels pages from `types` (page -> type; every page a first page unless in `follows`)
    and answers the boundary question with `continues` (None: the call fails)."""

    types: dict[int, str]
    follows: set[int] = field(default_factory=set)
    continues: bool | None = True
    checks: list[str] = field(default_factory=list)  # the boundary questions asked

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        texts = [item.text for item in content if isinstance(item, Text)]
        if schema_name == "check_document_boundary":
            self.checks.append(texts[0])
            if self.continues is None:
                raise LLMError("busy")
            return LLMResult(data={"continues": self.continues}, model="fake")
        numbers = [int(t.split()[2]) for t in texts if t.startswith("--- Page ")]
        rows = [
            {"page": n, "doc_type": self.types[n], "first_page": n not in self.follows,
             "title": f"doc {n}", "notes": f"notes of page {n}", "readable": True}
            for n in numbers
        ]  # fmt: skip
        return LLMResult(data={"pages": rows}, model="fake")

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        raise NotImplementedError


def pages(count: int = 10, typed: set[int] | None = None) -> list[Page]:
    typed = typed or set()
    return [
        Page(
            n,
            f"Typed text of page {n}" if n in typed else None,
            None if n in typed else picture(f"page {n}"),
            n in typed,
        )
        for n in range(1, count + 1)
    ]


def spans(found: Any) -> list[tuple[str, int, int]]:
    return [(p["doc_type"], p["page_from"], p["page_to"]) for p in found.parts]


async def test_a_document_that_continues_across_the_edge_is_kept_whole() -> None:
    assert PAGES_PER_CALL == 8
    llm = Script(EDGE, follows=PAN_ONE | {10})
    found = await find_parts(llm, pages(typed={8}), TYPES)
    assert (WORK, 8, 10) in spans(found)
    assert len(llm.checks) == 1
    assert "Page 8" in llm.checks[0] and WORK in llm.checks[0]
    assert "Typed text of page 8" in llm.checks[0]  # a typed page is described by its own text


async def test_a_new_document_at_the_edge_stays_separate() -> None:
    llm = Script(EDGE, follows=PAN_ONE | {10}, continues=False)
    found = await find_parts(llm, pages(), TYPES)
    assert (WORK, 8, 8) in spans(found) and (WORK, 9, 10) in spans(found)
    assert "notes of page 8" in llm.checks[0]  # a scan is described by the AI's notes


async def test_no_question_where_the_guess_does_not_decide_anything() -> None:
    types = {n: "pan_details" if n < 9 else WORK for n in range(1, 11)}
    different = Script(types, follows=PAN_ONE | {8, 10})
    await find_parts(different, pages(), TYPES)
    already_continues = Script(EDGE, follows=PAN_ONE | {9, 10})
    await find_parts(already_continues, pages(), TYPES)
    assert different.checks == already_continues.checks == []


async def test_inside_a_batch_an_annexure_is_kept_with_its_document() -> None:
    """Pages 3 and 4 in one batch: page 4 (an annexure with its own heading) was called a new
    document. Asked again, it continues page 3's document."""
    types = {n: WORK if n in (3, 4) else "pan_details" for n in range(1, 8)}
    llm = Script(types, follows={2, 5, 6, 7})
    found = await find_parts(llm, pages(7), TYPES)
    assert (WORK, 3, 4) in spans(found)
    assert len(llm.checks) == 1 and "Page 3" in llm.checks[0]


async def test_a_failed_question_keeps_the_first_answer() -> None:
    llm = Script(EDGE, follows=PAN_ONE | {10}, continues=None)
    found = await find_parts(llm, pages(), TYPES)
    assert (WORK, 8, 8) in spans(found) and (WORK, 9, 10) in spans(found)
    assert len(llm.checks) == 1


def test_the_question_is_counted_as_part_of_splitting_the_file() -> None:
    assert step_of("check_document_boundary") == "find_parts"


# Page 3 a work certificate; 4 called "other" (the start of an annexure), 5 continues 4,
# 6 a new "other" document, 7 a PAN card.
STRAY = {
    1: "pan_details",
    2: "pan_details",
    3: WORK,
    4: OTHER,
    5: OTHER,
    6: OTHER,
    7: "pan_details",
}


async def test_an_annexure_called_other_joins_the_document_before_it() -> None:
    llm = Script(STRAY, follows={2, 5})
    found = await find_parts(llm, pages(7), TYPES)
    assert (WORK, 3, 5) in spans(found)  # page 5 came along with page 4
    assert (OTHER, 6, 6) in spans(found)
    assert len(llm.checks) == 1 and "Page 3" in llm.checks[0]  # only page 4 was asked about


async def test_a_separate_other_document_stays_separate() -> None:
    llm = Script(STRAY, follows={2, 5}, continues=False)
    found = await find_parts(llm, pages(7), TYPES)
    assert (WORK, 3, 3) in spans(found) and (OTHER, 4, 5) in spans(found)
