"""The technical evaluation report as a PDF: any language, any length."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase.ttfonts import ShapedStr

from app.infrastructure.pdf import fonts
from app.infrastructure.pdf.fonts import NotPrintable, paragraph
from app.models import BidStatus
from app.modules.reports.technical import NOT_QUALIFIED, QUALIFIED, ReportBid, ReportData, Signatory
from app.modules.reports.technical_pdf import render
from app.pipelines.pages import read_pages

needs_font = pytest.mark.skipif(
    not fonts.marathi_font(), reason="the Marathi font is only in the image (Dockerfile)"
)


def bid(company: str, result: str = QUALIFIED, reason: str = "") -> ReportBid:
    status = BidStatus.QUALIFIED if result == QUALIFIED else BidStatus.DISQUALIFIED
    return ReportBid(uuid.uuid4(), company, None, status, result, reason)


DATA = ReportData(
    reference_no="05/2026-27",
    name_of_work="Lighting of the building",
    office="Executive Engineer, Pune",
    estimated_cost=Decimal("26206204"),
    envelope_opened_on=None,
    place=None,
    generated_at=datetime(2026, 12, 24, tzinfo=UTC),
    bids=[bid("Demo & Sons <Electricals>")],
    signatories=[Signatory("Executive Engineer", "A. B. Patil", "EE")],
)


def words(pdf: bytes) -> str:
    pages = read_pages(pdf, "application/pdf", 20)
    return " ".join(" ".join((p.text or "").split()) for p in pages)


def test_the_report_shows_the_tender_and_the_result() -> None:
    pdf, pages = render(DATA)
    text = words(pdf)
    assert pages == 1
    for part in ("05/2026-27", "2,62,06,204.00", "Demo & Sons <Electricals>", "Qualified"):
        assert part in text


@needs_font
def test_marathi_is_drawn_with_its_own_font() -> None:
    pdf, _ = render(
        replace(DATA, office="कार्यकारी अभियंता, (विद्युत) पुणे-1", name_of_work="PWD - विद्युत काम")
    )
    assert b"Lohit" in pdf
    assert "Executive Engineer" in words(pdf)  # the English around it is untouched


@needs_font
def test_marathi_letters_are_joined() -> None:
    """Unjoined, "कार्यकारी" would show its halant and "अभियंता" its vowel sign misplaced."""
    drawn = paragraph("Name: कार्यकारी अभियंता", ParagraphStyle("p"))
    drawn.wrap(500, 500)
    line = drawn.blPara.lines[0]
    texts = [f.text for f in line.words] if hasattr(line, "words") else line[1]
    assert any(isinstance(text, ShapedStr) for text in texts)


@pytest.mark.parametrize("text", ["ગુજરાતી", "工程", "✅ done"])
def test_letters_in_no_font_are_refused_not_drawn_as_boxes(text: str) -> None:
    with pytest.raises(NotPrintable):
        render(replace(DATA, name_of_work=text))


def test_marathi_is_refused_where_the_font_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fonts, "DEVANAGARI_FILE", Path("/nowhere.ttf"))
    monkeypatch.setattr(fonts, "marathi_font", fonts.marathi_font.__wrapped__)
    with pytest.raises(NotPrintable):
        paragraph("पुणे", ParagraphStyle("p"))


def test_very_long_values_still_make_a_report() -> None:
    long = "The turnover certificate is not signed by a chartered accountant. " * 200
    bids = [bid("Long Name Electricals " * 12, NOT_QUALIFIED, long) for _ in range(3)]
    pdf, pages = render(
        replace(
            DATA,
            reference_no="NIT/" + "2026-27/" * 14,
            office="Office of the Executive Engineer, " * 6,
            name_of_work="Electrical work " * 120,
            bids=bids,
            signatories=[Signatory("Role " * 20, "Name " * 20, "Designation " * 9)] * 10,
        )
    )
    assert pages > 3 and f"Page {pages} of {pages}" in words(pdf)
