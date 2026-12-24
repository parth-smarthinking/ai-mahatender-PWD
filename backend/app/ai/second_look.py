"""A second look before an officer is told that something is missing or doubtful.

The first comparison (app/ai/match.py) is quick and cheap and works with notes. Two of its
answers cost the officer time, or a bidder the tender, when they are wrong:
- not_found: the hard model reads all the notes once more;
- doubtful and not_met: the hard model sees the pages themselves.
A second look that fails, or proves nothing, leaves the first answer as it was.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.ai.llm import Content, Image, LLMClient, Text
from app.ai.match import (
    CONCURRENCY,
    RULES,
    Matching,
    NotedPage,
    Requirement,
    _schema,
    checked,
    match_requirements,
)

log = logging.getLogger(__name__)

PAGES_SHOWN = 5  # pictures per question
LOOK = """
You compared notes of the bidder's pages with this requirement and were not sure:
"{reason}"
Now you see the pages themselves. The pictures count, not the notes: decide again. Copy `words`
from the page that decides it, with its names and figures exactly as printed. Answer met if
everything the requirement asks for is there; answer doubtful only if you can name what is
missing or unreadable on these pages; not_met only if a page shows that a condition fails."""

# document_id, page -> the page as a PNG, or None
Picture = Callable[[str, int], Awaitable[bytes | None]]


async def second_look(
    llm: LLMClient,
    model: str,
    facts: str,
    requirements: list[Requirement],
    pages: list[NotedPage],
    matching: Matching,
    picture: Picture,
) -> int:
    """Improve `matching` in place; the number of answers that changed."""
    asked = {r.key: r for r in requirements}
    before = {key: answer["answer"] for key, answer in matching.answers.items()}
    missing = [r for r in requirements if before.get(r.key) == "not_found"]
    if missing:
        try:
            again = await match_requirements(llm, facts, missing, pages, model=model)
        except Exception:
            log.exception("could not confirm what was not found")
        else:
            _count(matching, again.models, again.input_tokens, again.output_tokens)
            for key, answer in again.answers.items():
                if answer["pages"] and answer["answer"] != "not_found":
                    matching.answers[key] = answer
                elif answer["answer"] == "not_found":
                    matching.answers[key] = {**answer, "confirmed": True}

    by_label = {p.label: p for p in pages}
    limit = asyncio.Semaphore(CONCURRENCY)

    async def look(key: str, answer: dict[str, Any]) -> None:
        async with limit:
            shown = _shown(answer, pages)
            pictures = await asyncio.gather(*(picture(p.document_id, p.page) for p in shown))
            content: list[Content] = [
                Text(facts),
                Text(f"REQUIREMENT\n- {key}: {asked[key].title} [{asked[key].detail}]"),
                Text(LOOK.format(reason=answer["reason"])),
            ]
            for page, png in zip(shown, pictures, strict=True):
                if png is not None:
                    content += [Text(f"[{page.label}]"), Image(png)]
            if not any(isinstance(item, Image) for item in content):
                return
            result = await llm.complete_json(
                system=RULES,
                content=content,
                schema_name="look_at_pages",
                schema=_schema([key]),
                model=model,
            )
        _count(matching, [result.model], result.input_tokens, result.output_tokens)
        rows = [row for row in result.data["answers"] if row["key"] == key]
        if not rows or rows[0]["answer"] == "not_found":
            return  # it saw only these pages: "not here" is not "nowhere"
        better = checked(rows[0], by_label, asked[key], looked=True)
        if better["pages"]:
            matching.answers[key] = {**better, "looked": True}

    unsure = [
        (key, answer)
        for key, answer in matching.answers.items()
        if key in asked and answer["answer"] in ("doubtful", "not_met") and answer["pages"]
    ]
    for problem in await asyncio.gather(
        *(look(key, answer) for key, answer in unsure), return_exceptions=True
    ):
        if isinstance(problem, asyncio.CancelledError):
            raise problem
        if isinstance(problem, BaseException):
            log.warning("a second look failed: %s: %s", type(problem).__name__, problem)
    return sum(before[k] != a["answer"] for k, a in matching.answers.items() if k in before)


def _shown(answer: dict[str, Any], pages: list[NotedPage]) -> list[NotedPage]:
    """The pages the answer named, and the first and last page of the document its best page
    is in: that is where a paper says what it is, and where it is signed."""
    at = {(p.document_id, p.page): p for p in pages}
    named = [at[k] for a in answer["pages"] if (k := (a["document_id"], a["page"])) in at]
    ends: list[NotedPage] = []
    if named and named[0].document:
        same = [
            p
            for p in pages
            if p.document == named[0].document and p.document_id == named[0].document_id
        ]
        ends = [same[0], same[-1]]
    chosen = list({p.label: p for p in [*named[:1], *ends, *named[1:]]}.values())[:PAGES_SHOWN]
    return sorted(chosen, key=lambda p: (p.filename, p.page))


def _count(matching: Matching, models: list[str], tokens_in: int, tokens_out: int) -> None:
    matching.input_tokens += tokens_in
    matching.output_tokens += tokens_out
    matching.models += [m for m in models if m not in matching.models]
