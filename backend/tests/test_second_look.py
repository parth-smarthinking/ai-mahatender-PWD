"""Before an officer is told "missing" or "doubtful", the AI looks again
(app/modules/evaluation/second_look.py)."""

import io
from typing import Any, cast

from PIL import Image as PILImage

from app.infrastructure.ai.llm import Content, Image, LLMClient, LLMError, LLMResult
from app.modules.checklists.requirements import ALL_PAPERS
from app.modules.evaluation.match import Matching, NotedPage, Requirement, checked
from app.modules.evaluation.second_look import second_look
from app.pipelines.find_parts import read_empty

NOTES = (
    "Affidavit on Rs. 100 non-judicial stamp paper 88AB 243783 of Asha Patil, director of Sample "
    "Electricals, attested by a notary on 9 December 2026"
)
PAGES = [
    NotedPage("F1-P1", "d", "all.pdf", 1, "Forwarding letter of Sample Electricals"),
    NotedPage("F1-P2", "d", "all.pdf", 2, NOTES),
]
AFFIDAVIT = Requirement("A", "Affidavit before a notary on Rs. 100 stamp paper")


def row(answer: str, words: str = "", pages: tuple[str, ...] = ()) -> dict[str, Any]:
    return {
        "key": "A", "answer": answer, "reason": "r", "pages": list(pages), "words": words,
        "company": "",
    }  # fmt: skip


class Eyes:
    """Answers the two questions of a second look, and remembers what it was shown."""

    def __init__(self, again: dict[str, Any] | None, looked: dict[str, Any] | None) -> None:
        self.again, self.looked = again, looked
        self.asked: list[tuple[str, str | None, int]] = []

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        pictures = sum(isinstance(item, Image) for item in content)
        self.asked.append((schema_name, model, pictures))
        found = self.again if schema_name == "match_again" else self.looked
        if found is None:
            raise LLMError("busy")
        return LLMResult(data={"answers": [found]}, model="hard")

    async def transcribe(self, **_: Any) -> Any:
        raise NotImplementedError


async def picture(document_id: str, page: int) -> bytes | None:
    return b"png"


async def after(llm: Eyes, first: dict[str, Any]) -> dict[str, Any]:
    by_label = {p.label: p for p in PAGES}
    matching = Matching(answers={"A": checked(first, by_label, AFFIDAVIT)})
    await second_look(llm, "hard", "facts", [AFFIDAVIT], PAGES, matching, picture)
    return matching.answers["A"]


# as printed on the page: not the words of the notes, but the same names and figures
PRINTED = "AFFIDAVIT I, Asha Patil, Director, Sample Electricals, stamp paper 88AB 243783"


async def test_a_doubt_is_decided_on_the_page_itself() -> None:
    llm = Eyes(None, row("met", PRINTED, ("F1-P2",)))
    result = await after(llm, row("doubtful", "attested by a notary", ("F1-P2",)))
    assert result["answer"] == "met" and result["pages"][0]["page"] == 2
    assert llm.asked == [("look_at_pages", "hard", 1)]  # no "not found": nothing to confirm


async def test_what_was_overlooked_is_found_and_then_seen() -> None:
    llm = Eyes(row("doubtful", "attested by a notary", ("F1-P2",)), row("met", PRINTED, ("F1-P2",)))
    assert (await after(llm, row("not_found")))["answer"] == "met"
    assert [name for name, *_ in llm.asked] == ["match_again", "look_at_pages"]


async def test_a_second_look_never_invents_a_pass() -> None:
    doubt = row("doubtful", "attested by a notary", ("F1-P2",))
    # other figures than the page has, or hardly any of its words
    for words in (PRINTED.replace("243783", "999999"), "all conditions fully satisfied here"):
        assert (await after(Eyes(None, row("met", words, ("F1-P2",))), doubt))[
            "answer"
        ] == "doubtful"
    # it fails, or does not see the paper on these pages: the first answer stays
    assert (await after(Eyes(None, None), doubt))["answer"] == "doubtful"
    assert (await after(Eyes(None, row("not_found")), doubt))["answer"] == "doubtful"
    assert (await after(Eyes(None, None), row("not_found")))["answer"] == "not_found"
    assert (await after(Eyes(row("not_found"), None), row("not_found")))["confirmed"] is True


def test_a_line_that_only_repeats_the_others_is_not_added() -> None:
    assert ALL_PAPERS.search("Envelope 1 must contain all documents listed on page 19.")
    assert ALL_PAPERS.search("Documents in support of the qualification criteria in clause 13")
    assert not ALL_PAPERS.search("Bidder must submit an affidavit on Rs. 100 stamp paper.")
    assert not ALL_PAPERS.search("Forwarding letter naming all partners of the firm.")


async def test_a_page_left_empty_by_a_lost_connection_is_read_again() -> None:
    class Reads:
        async def complete_json(self, **kwargs: Any) -> LLMResult:
            data = {"notes": "Affidavit, notary seal", "readable": True, "turn": "none"}
            return LLMResult(data=data, model="fake", input_tokens=1, output_tokens=1)

    image = io.BytesIO()
    PILImage.new("RGB", (60, 80), "white").save(image, "PNG")

    async def picture(page: int) -> bytes | None:
        return image.getvalue()

    notes = [
        {"page": 1, "notes": "Kept", "readable": True},
        {"page": 2, "notes": "", "readable": False},
    ]
    assert await read_empty(cast(LLMClient, Reads()), notes, picture) == 1
    assert notes[0]["notes"] == "Kept"
    assert notes[1] == {"page": 2, "notes": "Affidavit, notary seal", "readable": True}
