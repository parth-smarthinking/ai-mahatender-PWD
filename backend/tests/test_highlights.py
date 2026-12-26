"""Where the words the AI read are on a page: the yellow marks in the document viewer."""

import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.core.config import get_settings
from app.infrastructure.ocr.page_reader import Line, read_lines, split_line, turn_back
from app.modules.documents import highlights
from app.modules.documents.highlights import (
    Wanted,
    Word,
    find_facts,
    find_title,
    find_value,
    find_words,
    locate,
    parts_of,
    read_tsv,
    text_words,
    ways_to_say,
)
from app.pipelines.pages import page_picture

WORK = "Providing electrical installation to the Court building at Bandra"


def pdf(*lines: str, turn: int = 0) -> bytes:
    """One A4 page with a line of text every 100 points, the first near the top."""
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4)
    page.setPageRotation(turn)
    for n, line in enumerate(lines):
        page.drawString(72, 742 - 100 * n, line)
    page.save()
    return buffer.getvalue()


def words(*lines: str) -> list[Word]:
    return [
        Word(text, (n / 10, line / 10, (n + 1) / 10, (line + 0.5) / 10), line)
        for line, row in enumerate(lines)
        for n, text in enumerate(row.split())
    ]


def test_words_of_a_typed_page_have_their_place() -> None:
    found = find_words(text_words(pdf("COMPLETION CERTIFICATE", WORK), 1), WORK)
    assert len(found) == 1
    left, top, right, bottom = found[0]
    assert left == pytest.approx(72 / A4[0], abs=0.01)
    assert top < (A4[1] - 642) / A4[1] < bottom + 0.01  # the second line, from the top
    assert 0.5 < right < 0.8 and bottom - top < 0.03


def test_a_turned_page_is_marked_as_it_is_shown() -> None:
    [(left, top, right, bottom)] = find_words(text_words(pdf(WORK, turn=90), 1), WORK)
    assert bottom - top > right - left  # shown on its side, so the line runs down the page
    assert left > 0.8


def test_words_over_two_lines_give_two_boxes() -> None:
    page = words("Name of work Providing electrical", "installation to the Court", "Amount 100")
    boxes = find_words(page, "Providing electrical installation to the Court")
    assert [round(box[1], 1) for box in boxes] == [0.0, 0.1]
    assert boxes[0][0] == pytest.approx(0.3)  # not from "Name of work"


def test_a_label_beside_the_text_is_not_marked() -> None:
    page = words(
        "Est. No. 305 Providing electrical installation", "Subject :- to the Court building"
    )
    boxes = find_words(page, "Providing electrical installation to the Court building")
    assert [round(box[0], 1) for box in boxes] == [0.3, 0.2]


def test_a_title_in_two_languages_is_looked_for_in_each() -> None:
    assert ways_to_say("PAN card") == ["PAN card"]
    assert ways_to_say("Contractor licence (अनुज्ञप्ती)")[1:] == ["Contractor licence", "अनुज्ञप्ती"]
    # What is only added in brackets is not the document's name: the firm must not be marked
    assert "Bajaj Electricals" not in ways_to_say("Authorization Form (Bajaj Electricals)")


@pytest.mark.parametrize(
    ("title", "marked"),
    [
        (
            "Manufacturer's Authorization Form from Signify India",
            "MANUFACTURER'S AUTHORISATION FORM",
        ),
        ("Statement of profit and loss FY 2022-23", "STATEMENT OF PROFIT & LOSS"),
        ("Work order, Estimate 698 Chandrapur", "WORK ORDER"),
        ("Turnover certificate", ""),  # one word of it is on the page: not enough
        ("PAN card", ""),
    ],
)
def test_the_heading_is_marked_when_the_title_is_a_description(title: str, marked: str) -> None:
    page = words(
        "To Signify India Ltd certificate",
        "Ref MANUFACTURER'S AUTHORISATION FORM",
        "STATEMENT OF PROFIT & LOSS for the year",
        "WORK ORDER No 2023",
    )
    inside = [
        word.text
        for box in find_title(page, title)
        for word in page
        if box[0] <= word.box[0] and word.box[2] <= box[2] and box[1] == word.box[1]
    ]
    assert " ".join(inside) == marked


def test_a_few_misread_letters_still_match() -> None:
    page = words("M/s Parasrarn Projects Pvt Ltd", "has completed the work")
    assert find_words(page, "M/s. Parasram Projects Pvt. Ltd.")


@pytest.mark.parametrize(
    "wanted", ["Suryaprakash Electricals Pvt Ltd", "2023", "20-07-2024", "of", ""]
)
def test_no_mark_is_better_than_a_wrong_one(wanted: str) -> None:
    assert find_words(words("M/s Parasram Projects 920231", "completed 20-07-2021"), wanted) == []


def test_tesseract_table() -> None:
    head = "level page_num block_num par_num line_num word_num left top width height conf text"
    rows = [
        "1 1 0 0 0 0 0 0 1000 2000 -1 ",
        "5 1 1 1 1 1 100 200 50 20 96 PAN",
        "5 1 1 1 2 1 0 0 9 9 95  ",
    ]
    table = "\n".join("\t".join(r.split(" ", 11)) for r in [head, *rows])
    assert read_tsv(table) == [Word("PAN", (0.1, 0.1, 0.15, 0.11), 0)]


async def test_a_scan_is_read_by_tesseract_and_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def ocr(_: bytes, languages: str) -> list[Word]:
        calls.append(languages)
        return words("COMPLETION CERTIFICATE", WORK)

    monkeypatch.setattr(highlights, "ocr_words", ocr)
    monkeypatch.setattr(highlights, "read_lines", lambda *_: [])
    saved: highlights.PageWords = {}
    wanted = {
        "title": Wanted(1, ("Work completion paper", "Completion certificate")),
        "name_of_work": Wanted(1, (WORK,)),
        "client": Wanted(1, ("Zilla Parishad Nashik",)),
    }
    for _ in range(2):
        places = await locate(pdf(""), "application/pdf", wanted, saved)
        assert places["title"] and places["name_of_work"]
        assert places["client"] == []
    assert calls == ["eng"]
    assert set(saved) == {(1, "tesseract:eng"), (1, "rapidocr:eng")}


async def test_nobody_waits_for_the_slow_reader_to_see_a_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[bytes] = []

    def second(picture: bytes, _: bool) -> list[Line]:
        asked.append(picture)
        return [split_line("PERMANENT ACCOUNT NUMBER CARD", (0.1, 0.1, 0.5, 0.2))]

    monkeypatch.setattr(highlights, "ocr_words", lambda *_: [])
    monkeypatch.setattr(highlights, "read_lines", second)
    title = "Permanent account number"
    wanted = {"title": Wanted(1, (title,), title=title)}
    saved: highlights.PageWords = {}
    assert (await locate(pdf(""), "application/pdf", wanted, saved))["title"] == []
    assert asked == []
    # The background job has the time, and what it read is then there for everybody
    places = await locate(pdf(""), "application/pdf", wanted, saved, slow="always")
    assert places["title"] and len(asked) == 1
    assert (await locate(pdf(""), "application/pdf", wanted, saved))["title"] and len(asked) == 1


async def test_a_reader_that_failed_is_asked_again(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(highlights, "ocr_words", lambda *_: None)
    monkeypatch.setattr(highlights, "read_lines", lambda *_: None)
    saved: highlights.PageWords = {}
    places = await locate(pdf(""), "application/pdf", {"w": Wanted(1, (WORK,))}, saved)
    assert places["w"] == [] and saved == {}


async def test_a_typed_page_needs_no_tesseract(monkeypatch: pytest.MonkeyPatch) -> None:
    def never(*_: Any) -> list[Word]:
        raise AssertionError("not needed")

    monkeypatch.setattr(highlights, "ocr_words", never)
    places = await locate(pdf(WORK), "application/pdf", {"w": Wanted(1, (WORK,))})
    assert places["w"]


def test_without_tesseract_nothing_is_marked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", "")
    assert highlights.ocr_words(b"", "eng") is None


@pytest.mark.parametrize(
    ("line", "value", "marked"),
    [
        ("valid from 30-11-2023 to 29-11-2028 only", "2028-11-29", "29-11-2028"),
        ("valid up to 29/11/2028.", "2028-11-29", "29/11/2028."),
        ("Date: - 4 SEP 2026", "2026-09-04", "4 SEP 2026"),
        ("on 21st March, 2027 at Pune", "2027-03-21", "21st March, 2027"),
        ("Paid on 04-09-2026 12:30", "2026-09-04T12:30:00+05:30", "04-09-2026"),
        ("Total Fee in Rs. 1,52,860 only", "152860", "1,52,860"),
        ("B = Rs.512277480/- in hand", "512277480", "Rs.512277480/-"),
        ("EMD 81,600.00 paid", "81600.0", "81,600.00"),
        ("M/s Parasrarn Projects", "Parasram Projects", "Parasrarn Projects"),
        ("Number :27ABCCS1234F1Z1", "27ABCCS1234F1ZI", ":27ABCCS1234F1Z1"),  # the scan's "I"
        ("valid to29-11-2028 only", "2028-11-29", "to29-11-2028"),
        # another value must never be marked
        ("Turnover 2841796396 in all", "2841796296", None),
        ("valid up to 29-11-2023", "2028-11-29", None),
        ("GSTIN 27ABCDE1234F1Z6", "27ABCDE1234F1Z5", None),
        ("Receipt 9152860", "152860", None),
    ],
)
def test_the_checked_value_itself_is_found(line: str, value: str, marked: str | None) -> None:
    page = words(line)
    boxes = find_value(page, value)
    inside = [w.text for w in page if any(b[0] <= w.box[0] and w.box[2] <= b[2] for b in boxes)]
    assert " ".join(inside) == (marked or "")


def test_two_columns_are_not_one_amount() -> None:
    page = [Word("15", (0.1, 0, 0.12, 0.1), 0), Word("2,860", (0.5, 0, 0.55, 0.1), 0)]
    assert find_value(page, "152860") == []


async def test_a_value_is_marked_in_the_words_it_was_read_from() -> None:
    page = pdf("Bid of 29-11-2028", "Licence valid up to 29-11-2028")
    wanted = {
        "0": Wanted(1, ("Licence valid up to 29-11-2028",)),
        "value0": Wanted(1, ("2028-11-29",), True),
    }
    places = await locate(page, "application/pdf", wanted)
    [sentence], [value] = places["0"], places["value0"]
    assert sentence[1] <= value[1] + 0.01 and value[0] > sentence[0] + 0.05  # the second line


async def test_the_second_reader_is_asked_only_for_what_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[bool] = []

    def second(_: bytes, marathi: bool) -> list[Line]:
        asked.append(marathi)
        return [split_line("Number :27ABCCS1234F1ZI", (0.1, 0.1, 0.5, 0.2))]

    monkeypatch.setattr(highlights, "ocr_words", lambda *_: words("Number :27AAGCRAHI15F1ZI"))
    monkeypatch.setattr(highlights, "read_lines", second)
    saved: highlights.PageWords = {}
    missing = {"gstin/0": Wanted(1, ("27ABCCS1234F1ZI",), True, near="gstin")}
    places = await locate(pdf(""), "application/pdf", missing, saved)
    assert places["gstin/0"] and asked == [False]
    # Its value is found, so nobody has to look for the sentence around it
    known = {"n": Wanted(1, ("not on this page",)), "n/0": Wanted(1, ("Number",), True, near="n")}
    places = await locate(pdf(""), "application/pdf", known, saved)
    assert places["n/0"] and places["n"] == [] and asked == [False]


def test_marathi_digits_are_numbers() -> None:
    assert find_value(words("म.प. क्र. ४८१६३"), "48163")
    assert find_value(words("दिनांक ६/९/२०१९"), "2019-09-06")


def test_every_amount_of_a_table_is_looked_for() -> None:
    assert parts_of({"2024-25": 1328722187, "2025-26": None}) == ["1328722187"]
    assert parts_of([{"name": "Work", "balance_value_inr": 500}, {"name": "Work"}]) == [
        "Work",
        "500",
    ]
    assert parts_of("29 May") == ["29 May"] and parts_of(True) == [] and parts_of(None) == []


def page_of(*lines: str) -> list[Word]:
    return [
        Word(word, (0.1 * at, 0.1 * n, 0.1 * at + 0.09, 0.1 * n + 0.05), n)
        for n, line in enumerate(lines)
        for at, word in enumerate(line.split())
    ]


def marked(words: list[Word], text: str) -> list[str]:
    """What the marks cover."""
    return [
        " ".join(
            w.text for w in words if b[0] <= w.box[0] and w.box[2] <= b[2] and b[1] == w.box[1]
        )
        for b in find_facts(words, text)
    ]


def test_the_facts_of_the_ais_own_sentence_are_marked() -> None:
    receipt = page_of(
        "Tender Fee : 2,860", "EMD Amount : 1,50,000", "Total 1,52,860", "Page 2 2026"
    )
    said = "Tender fee Rs. 2,860; EMD Rs. 1,50,000; total Rs. 1,52,860, paid in 2026."
    assert marked(receipt, said) == ["2,860", "1,50,000", "1,52,860"]
    letter = page_of(
        "MANUFACTURER'S AUTHORIZATION FORM",
        "do hereby authorize",
        "M/s Suryadeep Projects Pvt.Ltd., Mumbai to submit a bid",
        "against IFB No.Tender Notice No. 05",
    )
    said = "authorizes M/s Suryadeep Projects Pvt. Ltd. to bid against IFB Tender Notice No. 05"
    assert marked(letter, said)[:2] == ["authorize", "M/s Suryadeep Projects"]
    work = page_of("Date of completion 20/07/2024", "Amount 58776664.00")
    said = "Cost of work 58776664, actual completion date 20-07-2024."
    assert set(marked(work, said)) == {"20/07/2024", "58776664.00"}


def test_facts_that_are_not_there_are_not_marked() -> None:
    page = page_of("Amount 1,53,860 on 21/07/2024", "Tender of 2026-27", "Name of the work")
    assert marked(page, "Total Rs. 1,52,860 on 20-07-2024 for 2026-27") == []
    assert marked(page, "The name is not in the list") == []


@pytest.mark.parametrize("turn", [90, 270])
def test_a_place_on_a_turned_page_is_turned_back(turn: int) -> None:
    page = Image.new("L", (400, 200), 255)
    page.paste(0, (40, 20, 120, 40))
    turned = page.rotate(turn, expand=True)
    left, top, right, bottom = Image.eval(turned, lambda v: 255 - v).getbbox() or (0, 0, 0, 0)
    w, h = turned.size
    back = turn_back((left / w, top / h, right / w, bottom / h), turn)
    assert back == pytest.approx((0.1, 0.1, 0.3, 0.2))


def test_the_marathi_model_reads_a_scan() -> None:
    pytest.importorskip("rapidocr")
    model = get_settings().ocr_marathi_model
    if not model.is_file() and not Path("/.dockerenv").exists():
        pytest.skip("optional Marathi model is not installed")
    assert model.is_file()
    page = page_picture(pdf("Licence number 48163 of 2019"), "application/pdf", 1)
    assert page and read_lines(page, marathi=True)


def test_rapidocr_reads_a_page_and_one_on_its_side() -> None:
    pytest.importorskip("rapidocr")
    page = page_picture(pdf("CA CERTIFICATE", "Turnover 2,41,60,56,119 only"), "application/pdf", 1)
    assert page is not None
    side = io.BytesIO()
    Image.open(io.BytesIO(page)).rotate(90, expand=True).save(side, format="PNG")
    for picture in (page, side.getvalue()):
        lines = read_lines(picture, marathi=False) or []
        found = [Word(text, box, n) for n, line in enumerate(lines) for text, box in line]
        assert len(find_value(found, "2416056119")) == 1
