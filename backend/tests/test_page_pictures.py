"""A typed page's signature and stamp are pictures its text cannot show; a hard-to-read page is
still read; the page notes describe and do not judge."""

import io
from typing import Any

from PIL import Image as PILImage
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from app.infrastructure.ai.llm import FakeLLM, Image, LLMError, LLMResult, Text
from app.modules.evaluation.bid_check import all_pages_seen
from app.modules.evaluation.match import NotedPage, Requirement, documents_of, match_requirements
from app.pipelines.find_parts import QUESTION, SEEN_CHARS, find_parts
from app.pipelines.pages import Page, halves, read_pages, stream_pages, turned
from tests.test_skip_pages import TYPES, Labeller, picture

PDF = "application/pdf"
DECLARATION = (
    "DECLARATION OF CONTRACTOR. We hereby declare that we have studied the site and the "
    "conditions of this tender. Name and Signature of Contractor(s) / Power of attorney holder"
)


def typed_page(picture_side: float | None) -> bytes:
    """A typed declaration, with a stamp-sized picture under it if `picture_side` (points)."""
    out = io.BytesIO()
    canvas = Canvas(out, pagesize=A4)
    canvas.drawString(72, 760, DECLARATION[:90])
    canvas.drawString(72, 740, DECLARATION[90:])
    if picture_side:
        stamp = PILImage.new("RGB", (80, 80), "purple")
        canvas.drawImage(ImageReader(stamp), 72, 600, picture_side, picture_side)
    canvas.showPage()
    canvas.save()
    return out.getvalue()


async def drawn(data: bytes, **options: bool) -> list[Any]:
    return [page async for page in stream_pages(data, PDF, 5, **options)]


async def test_a_typed_page_with_a_stamp_is_drawn_for_labelling_only() -> None:
    data = typed_page(picture_side=60)  # a 60-point stamp: about 0.7% of an A4 page
    [labelled] = await drawn(data, show_garbled=True, show_pictures=True)
    assert labelled.own_text and labelled.pictures and labelled.png is not None
    [elsewhere] = read_pages(data, PDF, 1)  # reading facts: the text alone, as before
    assert elsewhere.own_text and not elsewhere.pictures and elsewhere.png is None


async def test_a_page_without_pictures_or_with_only_a_dot_is_not_drawn() -> None:
    for data in (typed_page(None), typed_page(2)):  # a 2-point dot is a bullet, not a stamp
        [page] = await drawn(data, show_pictures=True)
        assert page.own_text and not page.pictures and page.png is None


class Describer(Labeller):
    """Notes say what the pictures show; records the instruction line it was given."""

    asked: str = ""

    async def complete_json(self, **kwargs: Any) -> Any:
        result = await super().complete_json(**kwargs)
        self.asked = kwargs["content"][1].text
        for row in result.data["pages"]:
            row["notes"] = "Round stamp of Suryadeep Projects with a signature over it " * 20
        return result


async def test_what_the_pictures_show_is_kept_before_the_pages_own_words() -> None:
    llm = Describer()
    [page] = await drawn(typed_page(60), show_garbled=True, show_pictures=True)
    found = await find_parts(llm, [page], TYPES)
    [notes] = found.notes
    assert "Pages 1 are typed and also shown as a picture" in llm.asked
    assert notes["notes"].startswith("[Seen on the page: Round stamp of Suryadeep Projects")
    assert page.text is not None and notes["notes"].endswith(" ".join(page.text.split()))
    seen = notes["notes"].split("] ", 1)[0]
    assert len(seen) == len("[Seen on the page: ") + SEEN_CHARS
    assert notes["from"] == "page text and AI" and notes["readable"]


async def test_a_typed_page_without_pictures_keeps_only_its_words() -> None:
    llm = Describer()
    [page] = await drawn(typed_page(None), show_garbled=True, show_pictures=True)
    [notes] = (await find_parts(llm, [page], TYPES)).notes
    assert "shown as a picture" not in llm.asked
    assert notes["from"] == "page text" and not notes["notes"].startswith("[Seen")


def test_the_notes_describe_and_do_not_judge() -> None:
    assert "not your opinion of it" in QUESTION
    assert "do not compare dates, names or figures" in QUESTION


async def test_a_hard_to_read_page_is_marked_for_the_comparison() -> None:
    llm = FakeLLM(answers={"match_requirements": {"answers": []}})
    pages = [
        NotedPage("F1-P1", "d", "f.pdf", 1, "Balance sheet of 2024-25", readable=False),
        NotedPage("F1-P2", "d", "f.pdf", 2, "PAN card of Ganesh Power Works"),
    ]
    await match_requirements(llm, "facts", [Requirement("R1", "EMD receipt")], pages)
    [call] = llm.calls
    notes, _ = call["content"]
    assert isinstance(notes, Text) and not any(isinstance(c, Image) for c in call["content"])
    assert "[F1-P1] (partly hard to read) Balance sheet of 2024-25" in notes.text
    assert "[F1-P2] PAN card of Ganesh Power Works" in notes.text


async def test_the_pages_of_one_document_are_judged_together() -> None:
    parts = [
        {"doc_type": "pan_details", "page_from": 1, "page_to": 1, "title": "PAN"},
        {"doc_type": "document_affidavit", "page_from": 3, "page_to": 4, "title": "Affidavit"},
        {"doc_type": "technical_other", "page_from": 5, "page_to": 6, "title": ""},
    ]
    documents = documents_of(parts, 2)
    assert documents == {
        3: "'Affidavit', F2-P3..P4",
        4: "'Affidavit', F2-P3..P4",
        5: "'technical_other', F2-P5..P6",
        6: "'technical_other', F2-P5..P6",
    }  # a one-page document needs no mark
    llm = FakeLLM(answers={"match_requirements": {"answers": []}})
    pages = [
        NotedPage("F2-P3", "d", "f.pdf", 3, "Rs 500 stamp paper", document=documents[3]),
        NotedPage("F2-P4", "d", "f.pdf", 4, "I have technical staff", False, documents[4]),
    ]
    await match_requirements(llm, "facts", [Requirement("R13", "Affidavit")], pages)
    text = llm.calls[0]["content"][0].text
    assert "[F2-P3] (page of 'Affidavit', F2-P3..P4) Rs 500 stamp paper" in text
    line = "[F2-P4] (page of 'Affidavit', F2-P3..P4) (partly hard to read) I have technical staff"
    assert line in text


def test_only_a_page_never_seen_can_hide_a_missing_paper() -> None:
    hard = {"unread": [{"filename": "f.pdf", "pages": [73, 74]}], "not_seen": 0}
    assert all_pages_seen(hard)  # hard to read, but read: "not found" stands
    assert not all_pages_seen({**hard, "not_seen": 2})  # never read: it may be there
    assert all_pages_seen({})
    # A check kept before "not_seen" existed: every listed page counts, as it did then.
    assert not all_pages_seen({"unread": [{"filename": "f.pdf", "pages": [3]}]})
    assert all_pages_seen({"unread": []})


# --- a hard-to-read page is looked at again before a person is asked ----------------------


def test_a_page_is_cut_into_two_overlapping_halves() -> None:
    page = PILImage.new("RGB", (1190, 1684), "white")
    buffer = io.BytesIO()
    page.save(buffer, format="PNG")
    top, bottom = (PILImage.open(io.BytesIO(h)) for h in halves(buffer.getvalue()))
    assert top.size == bottom.size == (1190, 842 + 50)  # 6% of 1684 shared, half each side
    assert top.width * top.height < 1_150_000  # small enough to be seen as it is


class Squinter(Labeller):
    """Finds every page hard to read; looking closer, reads it unless told it stays faint."""

    def __init__(self, stays_faint: bool = False, fails: bool = False) -> None:
        super().__init__()
        self.stays_faint, self.fails = stays_faint, fails
        self.closer: list[list[Any]] = []

    async def complete_json(self, **kwargs: Any) -> Any:
        if kwargs["schema_name"] == "look_closer":
            self.closer.append(kwargs["content"])
            if self.fails:
                raise LLMError("busy")
            data = {
                "notes": "Balance sheet: total Rs 81,99,63,844",
                "readable": self.stays_faint is False,
            }
            return LLMResult(data=data, model="m")
        result = await super().complete_json(**kwargs)
        for row in result.data["pages"]:
            row["readable"] = False
        return result


async def test_a_hard_page_read_well_up_close_is_not_left_to_the_officer() -> None:
    llm = Squinter()
    found = await find_parts(llm, [Page(1, None, picture("BALANCE SHEET 2024-25"))], TYPES)
    [content] = llm.closer
    assert [type(c) for c in content] == [Text, Image, Image]  # the question, top, bottom
    assert "two halves" in content[0].text and "(PAN)" in content[0].text
    [notes] = found.notes
    assert notes["notes"] == "Balance sheet: total Rs 81,99,63,844" and notes["readable"]


async def test_a_page_still_faint_up_close_stays_for_the_officer() -> None:
    [notes] = (
        await find_parts(
            Squinter(stays_faint=True), [Page(1, None, picture("BALANCE SHEET 2024-25"))], TYPES
        )
    ).notes
    assert notes["notes"] == "Balance sheet: total Rs 81,99,63,844" and not notes["readable"]


async def test_a_failed_closer_look_keeps_the_first_reading() -> None:
    [notes] = (
        await find_parts(
            Squinter(fails=True), [Page(1, None, picture("BALANCE SHEET 2024-25"))], TYPES
        )
    ).notes
    assert notes["notes"] == "PAN card page 1" and not notes["readable"]


async def test_a_typed_page_is_not_looked_at_again() -> None:
    llm = Squinter()
    await find_parts(llm, [Page(1, "typed text " * 10, None, own_text=True)], TYPES)
    assert llm.closer == []  # no picture to look at: its own text is its notes


def test_a_sideways_page_is_turned_upright() -> None:
    page = PILImage.new("RGB", (100, 200), "white")
    page.putpixel((0, 0), (255, 0, 0))  # red dot at the top left
    buffer = io.BytesIO()
    page.save(buffer, format="PNG")
    upright = PILImage.open(io.BytesIO(turned(buffer.getvalue(), "clockwise")))
    assert upright.size == (200, 100)
    assert upright.getpixel((199, 0)) == (255, 0, 0)  # turned clockwise: now top right


class Sideways(Labeller):
    """A page scanned sideways: hard to read until it is turned (the closer look says so)."""

    def __init__(self) -> None:
        super().__init__()
        self.closer = 0

    async def complete_json(self, **kwargs: Any) -> Any:
        if kwargs["schema_name"] == "look_closer":
            self.closer += 1
            if self.closer == 1:
                data = {"notes": "Sideways licence", "readable": False, "turn": "anticlockwise"}
            else:
                data = {"notes": "Supervisor licence of K. Vishwakarma", "readable": True}
            return LLMResult(data={**data, "turn": data.get("turn", "none")}, model="m")
        result = await super().complete_json(**kwargs)
        for row in result.data["pages"]:
            row["readable"] = False
        return result


async def test_a_page_scanned_sideways_is_read_once_turned() -> None:
    llm = Sideways()
    [notes] = (await find_parts(llm, [Page(1, None, picture("LICENCE BOOKLET"))], TYPES)).notes
    assert llm.closer == 2
    assert notes["notes"] == "Supervisor licence of K. Vishwakarma" and notes["readable"]


async def test_a_scan_without_notes_is_looked_at_again() -> None:
    class Silent(Squinter):
        async def complete_json(self, **kwargs: Any) -> Any:
            result = await super().complete_json(**kwargs)
            if kwargs["schema_name"] == "find_document_pages":
                for row in result.data["pages"]:
                    row["readable"], row["notes"] = True, ""
            return result

    llm = Silent()
    [notes] = (
        await find_parts(llm, [Page(1, None, picture("BALANCE SHEET 2024-25"))], TYPES)
    ).notes
    assert len(llm.closer) == 1 and notes["notes"].startswith("Balance sheet")
