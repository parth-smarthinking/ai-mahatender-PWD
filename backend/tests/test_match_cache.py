"""The bid check's comparison is sent so the provider can cache it (plan step 1.1).

OpenAI caches only an identical start of a request, and puts the answer schema at the very
start. Before this, each batch had its own schema and all batches went out at once: the
measured cache share of the comparison was 0%."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.infrastructure.ai.llm import Content, LLMError, LLMResult, Text, Transcript
from app.modules.evaluation.match import PER_CALL, NotedPage, Requirement, match_requirements

NOTES = "Electrical contractor licence No. EL-4521 issued to Suryaprakash Electricals valid upto"
PAGES = [NotedPage(f"F1-P{n}", "d1", "bid.pdf", n, f"{NOTES} 31.03.2028 page {n}") for n in (1, 2)]
REQUIREMENTS = [Requirement(f"r{n}", f"Requirement {n}", "detail") for n in range(PER_CALL * 2 + 3)]


@dataclass
class Recorder:
    """Answers every listed key as met, records each call and when it started and ended."""

    fail_first: bool = False
    calls: list[dict[str, Any]] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        number = len(self.calls)
        texts = [c for c in content if isinstance(c, Text)]
        text = "\n\n".join(c.text for c in texts)
        cached = [c.text for c in texts if c.cache]
        self.calls.append({"system": system, "schema": schema, "text": text, "cached": cached})
        self.events.append(f"start {number}")
        await asyncio.sleep(0.01)
        self.events.append(f"end {number}")
        if self.fail_first and number == 0:
            raise LLMError("busy")
        listed = [line[2:].split(":")[0] for line in text.splitlines() if line.startswith("- r")]
        keys = schema["properties"]["answers"]["items"]["properties"]["key"]["enum"]
        answers = [
            {
                "key": key,
                "answer": "met",
                "reason": "ok",
                "pages": ["F1-P1"],
                "words": NOTES,
                "company": "",
            }
            # also answers a key of another batch: it must be ignored, not double counted
            for key in [*listed, next(k for k in keys if k not in listed)]
        ]
        return LLMResult(data={"answers": answers}, model="m")

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        raise NotImplementedError


async def test_every_batch_sends_the_same_start() -> None:
    llm = Recorder()
    matching = await match_requirements(llm, "Bidder: X", REQUIREMENTS, PAGES)

    assert len(llm.calls) == 3
    first = llm.calls[0]
    for call in llm.calls[1:]:
        assert call["schema"] == first["schema"]  # one schema: the cache can start at token 1
        assert call["system"] == first["system"]
    keys = first["schema"]["properties"]["answers"]["items"]["properties"]["key"]["enum"]
    assert keys == [r.key for r in REQUIREMENTS]
    # the text differs only after the notes of every page
    shared = first["text"].split("REQUIREMENTS")[0]
    assert NOTES in shared
    assert all(call["text"].startswith(shared) for call in llm.calls)
    # that shared start is marked for caching, and it is all that is marked
    assert first["cached"] == [shared.rstrip("\n")]
    assert all(call["cached"] == first["cached"] for call in llm.calls)
    assert sorted(matching.answers) == sorted(r.key for r in REQUIREMENTS)
    assert matching.failed == []


async def test_the_first_batch_finishes_before_the_others_start() -> None:
    llm = Recorder()
    await match_requirements(llm, "Bidder: X", REQUIREMENTS, PAGES)
    assert llm.events[:2] == ["start 0", "end 0"]
    assert llm.events[2:4] == ["start 1", "start 2"]  # the rest still run side by side


async def test_an_answer_for_another_batch_is_ignored() -> None:
    llm = Recorder()
    matching = await match_requirements(llm, "Bidder: X", REQUIREMENTS[: PER_CALL + 1], PAGES)
    # each batch also answered one key it was not asked; every key still has one answer
    assert len(matching.answers) == PER_CALL + 1
    for call in llm.calls:
        listed = [line for line in call["text"].splitlines() if line.startswith("- r")]
        assert len(listed) <= PER_CALL


async def test_a_failed_first_batch_does_not_stop_the_others() -> None:
    llm = Recorder(fail_first=True)
    matching = await match_requirements(llm, "Bidder: X", REQUIREMENTS, PAGES)
    assert len(llm.calls) == 5  # the failed one is asked again in two halves
    assert matching.failed == []
    assert {r.key for r in REQUIREMENTS} == set(matching.answers)


async def test_every_batch_failing_raises() -> None:
    class Down(Recorder):
        async def complete_json(self, **kwargs: Any) -> LLMResult:
            raise LLMError("down")

    with pytest.raises(LLMError):
        await match_requirements(Down(), "Bidder: X", REQUIREMENTS, PAGES)


async def test_no_requirements_no_call() -> None:
    llm = Recorder()
    matching = await match_requirements(llm, "Bidder: X", [], PAGES)
    assert llm.calls == [] and matching.answers == {}
