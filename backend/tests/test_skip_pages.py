"""Blank pages and exact copies are not sent to the AI (plan step 1.3)."""

from dataclasses import dataclass, field
from typing import Any

from PIL import Image as PILImage
from PIL import ImageDraw, ImageFont

from app.infrastructure.ai.llm import Content, LLMError, LLMResult, Text, Transcript
from app.pipelines.find_parts import NOTHING, find_parts
from app.pipelines.pages import Page, _to_png, is_blank, read_pages, set_aside
from tests.helpers import SCANNED_LICENCE

TYPES = {"pan_details": "PAN card", "emd_receipt": "EMD receipt"}
TYPED = "PERMANENT ACCOUNT NUMBER card of Suryaprakash Electricals Pvt Ltd, PAN AAACS1234F"


def picture(word: str = "") -> bytes:
    """An A4 page picture as read_pages makes it (144 dpi), with this word in 12 pt."""
    image = PILImage.new("RGB", (1190, 1684), "white")
    if word:
        ImageDraw.Draw(image).text((500, 840), word, fill="black", font=ImageFont.load_default(24))
    return _to_png(image)


def test_only_an_empty_picture_is_blank() -> None:
    assert is_blank(Page(1, None, picture()))
    assert is_blank(Page(1, None, picture(".")))  # a speck of dust
    assert not is_blank(Page(1, None, picture("Index")))  # one word: sent
    assert not is_blank(Page(1, TYPED))  # any text: sent
    assert not is_blank(Page(1, "", None))


def test_a_scan_is_never_blank() -> None:
    (scan,) = read_pages(SCANNED_LICENCE.read_bytes(), "application/pdf", 5)
    assert scan.png is not None and not is_blank(scan)


def test_only_exact_copies_are_set_aside() -> None:
    image = picture("ANNEXURE - III")
    pages = [
        Page(1, TYPED),
        Page(2, None, picture()),  # blank
        Page(3, TYPED),  # the same text as page 1
        Page(4, None, image),
        Page(5, None, image),  # the same picture as page 4
        Page(6, TYPED + "."),  # one character more: not a copy
        Page(7, None, picture("ANNEXURE - IV")),  # looks alike, is not the same
    ]
    assert set_aside(pages) == {2: None, 3: 1, 5: 4}


@dataclass
class Labeller:
    """Labels every page it is sent as a PAN card (a new document on odd pages)."""

    fail_page: int | None = None  # every batch with this page in it fails
    sent: list[list[int]] = field(default_factory=list)

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        numbers = [
            int(item.text.split()[2])
            for item in content
            if isinstance(item, Text) and item.text.startswith("--- Page ")
        ]
        self.sent.append(numbers)
        if self.fail_page in numbers:
            raise LLMError("busy")
        rows = [
            {
                "page": n,
                "doc_type": "pan_details",
                "first_page": n % 2 == 1,
                "title": "PAN",
                "notes": f"PAN card page {n}",
                "readable": True,
            }
            for n in numbers
        ]
        return LLMResult(data={"pages": rows}, model="m")

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        raise NotImplementedError


def typed(number: int, text: str = TYPED) -> Page:
    return Page(number, f"{text} (page {number})" if text == TYPED else text)


async def test_blank_pages_are_not_sent_and_end_a_document() -> None:
    llm = Labeller()
    pages = [typed(1), typed(2), Page(3, None, picture()), typed(4)]
    found = await find_parts(llm, pages, TYPES)

    assert [n for batch in llm.sent for n in batch] == [1, 2, 4]
    by_page = {n["page"]: n for n in found.notes}
    assert "Blank page" in by_page[3]["notes"] and found.unread == []
    # the blank page ends the first PAN; page 4 starts another, as the AI's own label would
    assert [(p["page_from"], p["page_to"]) for p in found.parts] == [(1, 2), (4, 4)]
    assert all(p["doc_type"] != NOTHING for p in found.parts)


async def test_a_copy_gets_the_label_and_notes_of_its_original() -> None:
    llm = Labeller()
    pages = [typed(1), typed(2, "the same page"), typed(3, "the same page"), typed(4)]
    found = await find_parts(llm, pages, TYPES)

    assert [n for batch in llm.sent for n in batch] == [1, 2, 4]
    notes = {n["page"]: n["notes"] for n in found.notes}
    assert notes[3].startswith(notes[2]) and "same page as page 2" in notes[3]
    # page 3 copies page 2 (not a first page) and continues the document (so does page 4:
    # this scripted AI starts a document only on odd pages)
    assert [(p["page_from"], p["page_to"]) for p in found.parts] == [(1, 4)]


async def test_a_copy_right_after_its_first_page_continues_it() -> None:
    llm = Labeller()
    pages = [typed(1, "single page certificate"), typed(2, "single page certificate")]
    found = await find_parts(llm, pages, TYPES)
    assert llm.sent == [[1]]
    assert [(p["page_from"], p["page_to"]) for p in found.parts] == [(1, 2)]


async def test_a_copy_of_an_unread_page_is_unread_too() -> None:
    llm = Labeller(fail_page=1)  # also when it is asked again in smaller batches
    pages = [typed(n) for n in range(1, 9)] + [typed(9, "x" * 60), typed(10, "x" * 60)]
    pages[0] = typed(1, "the first page")
    pages.append(typed(11, "the first page"))  # a copy of page 1, whose batch fails
    found = await find_parts(llm, pages, TYPES)
    assert 1 in found.unread and 11 in found.unread
    assert 9 not in found.unread and 10 not in found.unread


async def test_a_file_of_blank_pages_makes_no_call() -> None:
    llm = Labeller()
    found = await find_parts(llm, [Page(1, None, picture()), Page(2, None, picture())], TYPES)
    assert llm.sent == [] and found.parts == [] and found.unread == []
