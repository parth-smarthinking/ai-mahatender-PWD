"""Draws the technical evaluation report as an A4 PDF (ReportLab, headings in English).

Three tables: the tender, the result of each bidder, and the sign-off. Every page carries the
office and report number at the top, and at the bottom the page number, when it was made, and
that Envelope No. 2 (the prices) has not been opened. A draft carries a large "DRAFT" mark.

Built-in Helvetica is used, so the file looks the same everywhere; names and titles in Marathi
are drawn in a Marathi font (fonts.py). The rupee sign is written "Rs.": Helvetica has none.
"""

import io
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.infrastructure.pdf.fonts import paragraph
from app.infrastructure.pdf.style import HEAD_FILL, INK, MUTED, RULE
from app.modules.reports.technical import NOT_QUALIFIED, QUALIFIED, ReportData

IST = timezone(timedelta(hours=5, minutes=30), "IST")
MARGIN = 16 * mm
TOP = 30 * mm  # room for the page header
BOTTOM = 24 * mm  # room for the page footer
HEADING = "Government of Maharashtra - Public Works Department"
NO_PRICE = (
    "Envelope No. 2 (financial bid) has not been opened. This report contains no price information."
)

_BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=12.5, textColor=INK)
_BOLD = ParagraphStyle("bold", parent=_BASE, fontName="Helvetica-Bold")
_HEAD = ParagraphStyle("head", parent=_BOLD, fontSize=9.5)
_TITLE = ParagraphStyle(
    "title", parent=_BOLD, fontSize=14, leading=18, alignment=TA_CENTER, spaceAfter=2 * mm
)
_SUB = ParagraphStyle("sub", parent=_BASE, alignment=TA_CENTER, textColor=MUTED)
_SECTION = ParagraphStyle(
    "section", parent=_BOLD, fontSize=11, leading=14, spaceBefore=5 * mm, spaceAfter=2 * mm
)


def _p(value: Any, style: ParagraphStyle = _BASE) -> Paragraph:
    return paragraph(value, style)


def inr(amount: Decimal) -> str:
    """Indian grouping: 12,34,56,789.00."""
    whole, _, paise = f"{abs(amount):.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join([*groups, tail])
    return f"{'-' if amount < 0 else ''}Rs. {whole}.{paise}"


def _date(value: Any) -> str:
    return value.strftime("%d-%m-%Y") if value else "-"


def _grid(
    widths: list[float],
    rows: list[list[Any]],
    *,
    header: bool = True,
    heights: list[float | None] | None = None,
) -> Table:
    # splitInRow: a row with many reasons may be taller than a page
    table = Table(
        rows, colWidths=widths, rowHeights=heights, repeatRows=1 if header else 0, splitInRow=1
    )
    style = [
        ("GRID", (0, 0), (-1, -1), 0.6, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), HEAD_FILL))
    table.setStyle(TableStyle(style))
    return table


def _tender_table(data: ReportData, width: float) -> Table:
    rows = [
        ("Tender reference no.", data.reference_no),
        ("Name of work", data.name_of_work),
        ("Office / division", data.office),
        ("Estimated cost (put to tender)", inr(data.estimated_cost)),
        ("Envelope No. 1 opened on", _date(data.envelope_opened_on)),
        ("Bids received", str(len(data.bids))),
    ]
    table = _grid(
        [width * 0.34, width * 0.66],
        [[_p(k, _BOLD), _p(v)] for k, v in rows],
        header=False,
    )
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), HEAD_FILL)]))
    return table


def _result_table(data: ReportData, width: float) -> Table:
    rows: list[list[Any]] = [
        [_p(h, _HEAD) for h in ("Sr", "Bidder", "Bid ID", "Result", "Reason if not qualified")]
    ]
    for sr, bid in enumerate(data.bids, start=1):
        rows.append(
            [
                _p(sr),
                _p(bid.company),
                _p(bid.official_bid_id or "-"),
                _p(bid.result, _BOLD),
                _p(bid.reason or "-"),
            ]
        )
    table = _grid([width * f for f in (0.06, 0.25, 0.14, 0.14, 0.41)], rows)
    marks = []
    for i, bid in enumerate(data.bids, start=1):
        if bid.result == QUALIFIED:
            marks.append(("TEXTCOLOR", (3, i), (3, i), colors.HexColor("#166534")))
        elif bid.result == NOT_QUALIFIED:
            marks.append(("TEXTCOLOR", (3, i), (3, i), colors.HexColor("#991b1b")))
    if marks:
        table.setStyle(TableStyle(marks))
    return table


def _signoff_table(data: ReportData, width: float) -> Table:
    # The role has a column only if one was given.
    roles = any(s.role for s in data.signatories)
    heads = ["Name", "Designation", "Signature", "Date"]
    rows: list[list[Any]] = [[_p(h, _HEAD) for h in (["Role", *heads] if roles else heads)]]
    for s in data.signatories:
        cells = [_p(s.name), _p(s.designation), _p(""), _p("")]
        rows.append([_p(s.role), *cells] if roles else cells)
    # Signature rows are tall, to leave room to sign by hand.
    widths = [width * f for f in ((0.2, 0.24, 0.24, 0.18, 0.14) if roles else (0.32, 0.3, 0.22, 0.16))]
    heights: list[float | None] = [None]
    for row in rows[1:]:
        text = max(cell.wrap(w - 10, 1000)[1] for cell, w in zip(row, widths, strict=True))
        heights.append(max(14 * mm, text + 9))
    return _grid(widths, rows, heights=heights)


_MARK = ParagraphStyle("mark", parent=_BASE, fontSize=8.5, leading=11, textColor=MUTED)
_MARK_RIGHT = ParagraphStyle("mark right", parent=_MARK, alignment=TA_RIGHT)
_MARK_OFFICE = ParagraphStyle("mark office", parent=_MARK, fontName="Helvetica-Bold", textColor=INK)


def _line(canvas: Any, value: str, style: ParagraphStyle, x: float, y: float, width: float) -> None:
    """One line of text at a fixed place, cut with "..." if it is too long for its width."""
    line = _p(value, style)
    _, height = line.wrap(width, 1000)
    while height > style.leading and len(value) > 4:
        value = value[: int(len(value) * 0.9)].rstrip()
        line = _p(f"{value}...", style)
        _, height = line.wrap(width, 1000)
    line.drawOn(canvas, x, y - 2)


def _page_marks(data: ReportData) -> type[pdfcanvas.Canvas]:
    """A canvas that knows the page count, so every page can say "Page X of Y"."""
    generated = data.generated_at.astimezone(IST).strftime("%d-%m-%Y %H:%M IST")

    class Marked(pdfcanvas.Canvas):  # type: ignore[misc]  # ReportLab has no type hints
        pages_total = 0

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._saved: list[dict[str, Any]] = []

        def showPage(self) -> None:
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._saved)
            Marked.pages_total = total
            for state in self._saved:
                self.__dict__.update(state)
                self._draw(total)
                super().showPage()
            super().save()

        def _draw(self, total: int) -> None:
            width, height = A4
            self.saveState()
            if not data.final:
                self.setFillColor(colors.Color(0.85, 0.1, 0.1, alpha=0.12))
                self.setFont("Helvetica-Bold", 96)
                self.translate(width / 2, height / 2)
                self.rotate(40)
                self.drawCentredString(0, -30, "DRAFT")
                self.rotate(-40)
                self.translate(-width / 2, -height / 2)
            # header
            half = (width - 2 * MARGIN) / 2
            _line(self, HEADING, _MARK, MARGIN, height - 12 * mm, half)
            tender = f"Tender {data.reference_no}"
            _line(self, tender, _MARK_RIGHT, width / 2, height - 12 * mm, half)
            self.setFillColor(INK)
            self.setFont("Helvetica-Bold", 9)
            _line(self, data.office, _MARK_OFFICE, MARGIN, height - 17 * mm, half)
            self.drawRightString(
                width - MARGIN, height - 17 * mm, "Technical Evaluation Report (Envelope No. 1)"
            )
            self.setStrokeColor(RULE)
            self.setLineWidth(0.6)
            self.line(MARGIN, height - 20 * mm, width - MARGIN, height - 20 * mm)
            # footer
            self.line(MARGIN, 17 * mm, width - MARGIN, 17 * mm)
            self.setFillColor(MUTED)
            self.setFont("Helvetica", 8)
            made = f"Generated {generated} | Tender {data.reference_no}"
            _line(self, made, _MARK, MARGIN, 12.5 * mm, half * 1.6)
            self.drawRightString(width - MARGIN, 12.5 * mm, f"Page {self._pageNumber} of {total}")
            self.setFont("Helvetica-Oblique", 7.5)
            self.drawString(MARGIN, 8 * mm, NO_PRICE)
            self.restoreState()

    return Marked


def render(data: ReportData) -> tuple[bytes, int]:
    """The PDF's bytes and its number of pages."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=TOP,
        bottomMargin=BOTTOM,
        title=f"Technical Evaluation Report, tender {data.reference_no}",
        author=data.office,
        subject=f"Tender {data.reference_no}",
        creator="MahaTender",
    )
    width = A4[0] - 2 * MARGIN
    story: list[Any] = [
        Paragraph("TECHNICAL EVALUATION REPORT", _TITLE),
        _p("Envelope No. 1 (technical bid)", _SUB),
    ]
    if not data.final:
        story.append(
            _p("DRAFT: the evaluation of some bidders is not complete. Not for upload.", _SUB)
        )
    story += [
        Paragraph("1. Tender details", _SECTION),
        _tender_table(data, width),
        Paragraph("2. Result of technical evaluation", _SECTION),
        _result_table(data, width),
        Spacer(1, 2 * mm),
        _p(
            "Only the bidders shown as Qualified are eligible for opening of Envelope No. 2 "
            "(financial bid)."
        ),
        Paragraph("3. Sign-off", _SECTION),
        _signoff_table(data, width),
        Spacer(1, 4 * mm),
        _p(f"Place: {data.place or '____________________'}"),
    ]
    marked = _page_marks(data)
    doc.build(story, canvasmaker=marked)
    return buffer.getvalue(), marked.pages_total


def generated_now() -> datetime:
    return datetime.now(UTC)
