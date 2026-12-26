"""The shortfall letter as a file, for a bidder who has no email: Word (to edit) or PDF.

What it says is made once (`content`) and drawn twice. The Word file is written with Python's
own zip and XML tools: it is one page of text and a table, so no extra library is needed.
"""

import io
import zipfile
from dataclasses import dataclass
from datetime import date
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.infrastructure.pdf.fonts import paragraph
from app.infrastructure.pdf.style import HEAD_FILL, INK, MUTED, RULE
from app.modules.shortfalls.email import ShortfallLetter

HEAD = ("No.", "Document or requirement", "Status", "Reason", "Tender page")
SHARES = (0.06, 0.34, 0.14, 0.35, 0.11)  # the widths of the columns
MARGIN = 18 * mm


@dataclass(frozen=True)
class Content:
    office: str
    before: list[tuple[str, str]]  # ("Date", "24-12-2026"), above the text
    opening: str
    rows: list[tuple[str, ...]]
    closing: list[str]
    sign: list[str]


def content(letter: ShortfallLetter, today: date) -> Content:
    when = (
        f"Please submit these documents on or before {letter.reply_by:%d-%m-%Y}."
        if letter.reply_by
        else "Please submit these documents at the earliest."
    )
    return Content(
        office=letter.office,
        before=[
            ("Letter No.", "____________________"),
            ("Date", f"{today:%d-%m-%Y}"),
            ("To", f"M/s {letter.bidder.removeprefix('M/s').lstrip('. ')}"),
            ("Subject", f"Shortfall documents for Tender {letter.tender_ref}"),
            ("Name of work", letter.tender_title),
        ],
        opening=(
            "While examining your technical bid (Envelope No. 1) for the above tender, the "
            "following documents were found missing, incomplete or could not be verified:"
        ),
        rows=[
            (
                str(number),
                item.name,
                item.status or "Required",
                item.reason or "-",
                f"Page {item.tender_page}" if item.tender_page else "-",
            )
            for number, item in enumerate(letter.missing, 1)
        ],
        closing=[
            f"{when} If they are not received, your bid will be evaluated on the documents "
            "already submitted.",
        ],
        sign=["Name: ____________________", "Tender Officer", letter.office],
    )


# --- PDF ----------------------------------------------------------------------------------

_BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=10, leading=13.5, textColor=INK)
_CELL = ParagraphStyle("cell", parent=_BASE, fontSize=9, leading=11.5)
_HEAD = ParagraphStyle("head", parent=_CELL, fontName="Helvetica-Bold")
_BOLD = ParagraphStyle("bold", parent=_BASE, fontName="Helvetica-Bold")
_OFFICE = ParagraphStyle("office", parent=_BOLD, fontSize=13, leading=17, alignment=TA_CENTER)


def _footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(A4[0] - MARGIN, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def pdf(letter: ShortfallLetter, today: date) -> bytes:
    """Raises NotPrintable if the letter needs the Word file."""
    says = content(letter, today)
    width = A4[0] - 2 * MARGIN

    def p(text: str, style: ParagraphStyle = _BASE) -> Paragraph:
        return paragraph(text, style)

    before = Table(
        [[p(name, _BOLD), p(value)] for name, value in says.before],
        colWidths=[width * 0.18, width * 0.82],
    )
    before.setStyle(
        TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, -1), 0)])
    )
    table = Table(
        [[p(h, _HEAD) for h in HEAD], *([p(cell, _CELL) for cell in row] for row in says.rows)],
        colWidths=[width * part for part in SHARES],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.6, RULE),
                ("BACKGROUND", (0, 0), (-1, 0), HEAD_FILL),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    gap = Spacer(1, 5 * mm)
    story = [
        *([p(says.office, _OFFICE), gap] if says.office else []),
        *(before, gap, p(says.opening), Spacer(1, 3 * mm), table, gap),
        KeepTogether(
            [*(p(text) for text in says.closing), Spacer(1, 16 * mm)]
            + [p(line) for line in says.sign if line]
        ),
    ]
    file = io.BytesIO()
    SimpleDocTemplate(
        file,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=f"Shortfall letter, tender {letter.tender_ref}",
        creator="MahaTender",
    ).build(story, onFirstPage=_footer, onLaterPages=_footer)
    return file.getvalue()


# --- Word ---------------------------------------------------------------------------------

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_OFFICE_DOCUMENT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml"
_TWIPS = 9866  # the width of the text: A4 less two margins of 18 mm, in twentieths of a point
_FONTS = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Mangal"/>'

_PARTS = {
    "[Content_Types].xml": (
        f'{_XML}<Types xmlns="{_PACKAGE}/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f'<Override PartName="/word/document.xml" ContentType="{_WORD}.document.main+xml"/>'
        f'<Override PartName="/word/styles.xml" ContentType="{_WORD}.styles+xml"/></Types>'
    ),
    "_rels/.rels": (
        f'{_XML}<Relationships xmlns="{_PACKAGE}/relationships"><Relationship Id="rId1" '
        f'Type="{_OFFICE_DOCUMENT}/officeDocument" Target="word/document.xml"/></Relationships>'
    ),
    "word/_rels/document.xml.rels": (
        f'{_XML}<Relationships xmlns="{_PACKAGE}/relationships"><Relationship Id="rId1" '
        f'Type="{_OFFICE_DOCUMENT}/styles" Target="styles.xml"/></Relationships>'
    ),
    "word/styles.xml": (
        f"{_XML}<w:styles {_W}><w:docDefaults><w:rPrDefault><w:rPr>{_FONTS}"
        '<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>'
        '<w:spacing w:after="80"/></w:pPr></w:pPrDefault></w:docDefaults></w:styles>'
    ),
}


def _run(text: str, bold: bool = False, size: int = 20) -> str:
    # Characters that XML does not allow would make the whole file unreadable
    text = "".join(ch for ch in text if ch >= " " and ch not in "\ufffe\uffff")
    strong = "<w:b/><w:bCs/>" if bold else ""
    return (
        f'<w:r><w:rPr>{strong}<w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr>'
        f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'
    )


def _par(*runs: str, center: bool = False, above: int = 0) -> str:
    place = '<w:jc w:val="center"/>' if center else ""
    space = f'<w:spacing w:before="{above}" w:after="80"/>'
    return f"<w:p><w:pPr>{space}{place}</w:pPr>{''.join(runs)}</w:p>"


def _row(cells: tuple[str, ...], head: bool = False) -> str:
    fill = '<w:shd w:val="clear" w:color="auto" w:fill="E5E7EB"/>' if head else ""
    drawn = "".join(
        f'<w:tc><w:tcPr><w:tcW w:w="{int(_TWIPS * part)}" w:type="dxa"/>{fill}</w:tcPr>'
        f"{_par(_run(cell, head, 18))}</w:tc>"
        for cell, part in zip(cells, SHARES, strict=True)
    )
    repeat = "<w:tblHeader/>" if head else ""
    return f"<w:tr><w:trPr><w:cantSplit/>{repeat}</w:trPr>{drawn}</w:tr>"


def docx(letter: ShortfallLetter, today: date) -> bytes:
    says = content(letter, today)
    sides = ("top", "left", "bottom", "right", "insideH", "insideV")
    borders = "".join(f'<w:{s} w:val="single" w:sz="4" w:color="9CA3AF"/>' for s in sides)
    grid = "".join(f'<w:gridCol w:w="{int(_TWIPS * part)}"/>' for part in SHARES)
    body = [
        _par(_run(says.office, True, 26), center=True) if says.office else "",
        *(_par(_run(f"{name}: ", True), _run(value)) for name, value in says.before),
        _par(_run(says.opening), above=200),
        f'<w:tbl><w:tblPr><w:tblW w:w="{_TWIPS}" w:type="dxa"/><w:tblBorders>{borders}'
        '</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="50" w:type="dxa"/>'
        '<w:left w:w="100" w:type="dxa"/><w:bottom w:w="50" w:type="dxa"/>'
        '<w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        f"<w:tblGrid>{grid}</w:tblGrid>",
        _row(HEAD, head=True),
        *(_row(row) for row in says.rows),
        "</w:tbl>",
        *(_par(_run(text), above=200) for text in says.closing),
        *(
            _par(_run(line), above=0 if n else 900)
            for n, line in enumerate(line for line in says.sign if line)
        ),
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1020" w:right="1020" '
        'w:bottom="1020" w:left="1020" w:header="500" w:footer="500" w:gutter="0"/></w:sectPr>',
    ]
    file = io.BytesIO()
    with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as package:
        for name, text in _PARTS.items():
            package.writestr(name, text)
        document = f"{_XML}<w:document {_W}><w:body>{''.join(body)}</w:body></w:document>"
        package.writestr("word/document.xml", document)
    return file.getvalue()
