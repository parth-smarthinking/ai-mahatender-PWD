"""Draw the estimate pages of a DTP from the typed items: Schedule B and the technical
specifications, in the layout the division's estimate software prints.

The pages are new (nothing to fill in), so they are drawn here as real text and lines and
then put into the filled DTP at the place the template names. Every figure is worked out by
code in items.py; this module only lays them out.
"""

import io
import math
from dataclasses import dataclass, field
from typing import Any

import pypdfium2 as pdfium

from app.core.pdfium import PDFIUM_LOCK
from app.tender_docs.items import Item, figure, rate_words, rounded, total, total_words
from app.tender_docs.pdf_fill import _Writer

PAGE = (595.32, 841.92)  # A4, like the division's DTP
LEFT, RIGHT, TOP, BOTTOM = 24.0, 576.0, 800.0, 70.0
SIZE, LEADING, PAD = 7.5, 9.0, 3.0

# Schedule B columns: (x where it starts, heading); the last one ends at RIGHT.
SCHEDULE_COLUMNS = [
    (LEFT, "No"), (56.0, "Quantity"), (100.0, "Item of Work"), (322.0, "In Figures"),
    (374.0, "In Words"), (466.0, "Unit"), (514.0, "Amount"),
]  # fmt: skip
SPEC_COLUMNS = [(LEFT, "Item No. of Schedule-B"), (92.0, "Specification Code"),
                (166.0, "Technical Specification")]  # fmt: skip


@dataclass
class Drawn:
    data: bytes
    pages: int
    texts: list[str] = field(default_factory=list)  # what was printed, for the checks


class _Pages:
    """A pen that moves down the page and starts a new page when it runs out of room."""

    def __init__(self, pdf: pdfium.PdfDocument, writer: _Writer, header: Any) -> None:
        self.pdf, self.writer, self.header = pdf, writer, header
        self.pages: list[Any] = []
        self.y = 0.0
        self.new_page()

    @property
    def page(self) -> Any:
        return self.pages[-1]

    def new_page(self) -> None:
        self.pages.append(self.pdf.new_page(*PAGE))
        self.y = self.header(self)

    def room(self) -> float:
        return self.y - BOTTOM

    def text(self, text: str, x: float, y: float, size: float = SIZE, font: str = "sans") -> None:
        self.writer.text(self.page, text, x, y, size, font)

    def right(self, text: str, x_right: float, y: float, size: float = SIZE,
              font: str = "sans") -> None:  # fmt: skip
        self.text(text, x_right - self.writer.width(text, size, font), y, size, font)

    def centre(self, text: str, x0: float, x1: float, y: float, size: float = SIZE,
               font: str = "sans") -> None:  # fmt: skip
        self.text(text, x0 + (x1 - x0 - self.writer.width(text, size, font)) / 2, y, size, font)

    def hline(self, x0: float, x1: float, y: float, width: float = 0.6) -> None:
        self.writer.clear(self.page, [x0, y - width / 2, x1, y + width / 2], color=(0, 0, 0))

    def vline(self, x: float, y0: float, y1: float, width: float = 0.6) -> None:
        self.writer.clear(self.page, [x - width / 2, y0, x + width / 2, y1], color=(0, 0, 0))

    def wrap(self, text: str, width: float, size: float = SIZE, font: str = "sans") -> list[str]:
        lines: list[str] = []
        for paragraph in text.splitlines() or [""]:
            lines.extend(self.writer.wrap(paragraph, width, size, font) or [""])
        return lines


def _cells(pen: _Pages, columns: list[tuple[float, str]], values: list[tuple[str, str]]
           ) -> list[list[str]]:  # fmt: skip
    """Each cell's lines. values: (text, align) per column."""
    edges = [c[0] for c in columns] + [RIGHT]
    return [
        pen.wrap(text, edges[i + 1] - edges[i] - 2 * PAD) for i, (text, _align) in enumerate(values)
    ]


def _table_rows(
    pen: _Pages, columns: list[tuple[float, str]], rows: list[list[tuple[str, str]]],
    printed: list[str],
) -> None:  # fmt: skip
    """Rows under the page header; a row too tall for what is left continues on the next page."""
    edges = [c[0] for c in columns] + [RIGHT]
    for values in rows:
        lines = _cells(pen, columns, values)
        done = 0
        height = max(len(c) for c in lines)
        while done < height:
            fits = int((pen.room() - 2 * PAD) // LEADING)
            if fits < 2 and pen.room() < (height - done) * LEADING + 2 * PAD:
                _close_columns(pen, edges)
                pen.new_page()
                continue
            take = min(height - done, max(fits, 1))
            top = pen.y
            for i, cell in enumerate(lines):
                x0, x1 = edges[i], edges[i + 1]
                for k, line in enumerate(cell[done : done + take]):
                    y = top - PAD - SIZE - k * LEADING
                    align = values[i][1]
                    if align == "right":
                        pen.right(line, x1 - PAD, y)
                    elif align == "centre":
                        pen.centre(line, x0, x1, y)
                    else:
                        pen.text(line, x0 + PAD, y)
            pen.y = top - take * LEADING - 2 * PAD
            done += take
            if done < height:
                _close_columns(pen, edges)
                pen.new_page()
        printed.extend(v[0] for v in values if v[0])
    _close_columns(pen, edges)


def _close_columns(pen: _Pages, edges: list[float]) -> None:
    """Column lines from the header down to where the pen stopped, and a line under it."""
    top = getattr(pen, "table_top", pen.y)
    for x in edges:
        pen.vline(x, pen.y, top)
    pen.hline(LEFT, RIGHT, pen.y)


def _memorandum_header(title: str, memo: str) -> Any:
    def header(pen: _Pages) -> float:
        y = TOP
        pen.right("Deputy Engineer", RIGHT - 120, y, 8, "sans")
        y -= 22
        pen.centre(title, LEFT, RIGHT, y, 11, "sans-bold")
        y -= 10
        for line in pen.wrap(memo, RIGHT - LEFT, 8):
            pen.text(line, LEFT, y, 8)
            y -= 9.5
        y -= 4
        # two-level heading: "Estimated Rates (Rs)" over In Figures | In Words
        edges = [c[0] for c in SCHEDULE_COLUMNS] + [RIGHT]
        top, mid, bottom = y, y - 14, y - 28
        pen.hline(LEFT, RIGHT, top)
        pen.hline(edges[3], edges[5], mid)
        pen.hline(LEFT, RIGHT, bottom)
        for i, (_x, name) in enumerate(SCHEDULE_COLUMNS):
            if i in (3, 4):
                pen.centre(name, edges[i], edges[i + 1], bottom + 4.5, 7, "sans-bold")
            else:
                pen.centre(name, edges[i], edges[i + 1], bottom + 11, 7, "sans-bold")
        pen.centre("Estimated Rates (Rs)", edges[3], edges[5], mid + 4.5, 7, "sans-bold")
        for x in edges:
            pen.vline(x, bottom, top if x not in (edges[4],) else mid)
        pen.table_top = bottom  # type: ignore[attr-defined]
        _footer(pen)
        return bottom

    return header


def _footer(pen: _Pages) -> None:
    pen.text("Contractor", 70, 40, 8, "sans-bold")
    pen.centre("No. of Correction", LEFT, RIGHT, 40, 8, "sans-bold")
    pen.right("Executive Engineer", RIGHT, 40, 8, "sans-bold")


def _spec_header(estimate: str, work: str) -> Any:
    def header(pen: _Pages) -> float:
        y = TOP
        pen.centre("Detailed Technical Specifications", LEFT, RIGHT, y, 11, "sans-bold")
        width = pen.writer.width("Detailed Technical Specifications", 11, "sans-bold")
        pen.hline((LEFT + RIGHT - width) / 2, (LEFT + RIGHT + width) / 2, y - 2, 0.7)
        y -= 18
        pen.hline(LEFT, RIGHT, y, 0.8)
        y -= 16
        pen.right("Estimate No. :", 96, y, 7.5, "sans-bold")
        pen.text(estimate, 100, y, 7.5)
        y -= 14
        pen.right("Name of Work :", 96, y, 7.5, "sans-bold")
        for line in pen.wrap(work, RIGHT - 100, 7.5):
            pen.text(line, 100, y, 7.5)
            y -= 9
        y -= 6
        edges = [c[0] for c in SPEC_COLUMNS] + [RIGHT]
        top, bottom = y, y - 24
        pen.hline(LEFT, RIGHT, top, 0.8)
        pen.hline(LEFT, RIGHT, bottom, 0.8)
        for i, (_x, name) in enumerate(SPEC_COLUMNS):
            words = pen.wrap(name, edges[i + 1] - edges[i] - 4, 7, "sans-bold")
            for k, line in enumerate(words[:2]):
                pen.centre(line, edges[i], edges[i + 1], top - 10 - k * 8, 7, "sans-bold")
        pen.table_top = bottom  # type: ignore[attr-defined]
        return bottom

    return header


def _schedule_b(pdf: pdfium.PdfDocument, writer: _Writer, items: list[Item], memo: str,
                closing: list[str], printed: list[str]) -> list[Any]:  # fmt: skip
    pen = _Pages(pdf, writer, _memorandum_header("SCHEDULE - B", memo))
    rows = [
        [
            (str(i.number), "centre"),
            (figure(i.quantity, 3), "right"),
            (i.description, "left"),
            (figure(i.rate), "right"),
            (rate_words(i.rate), "left"),
            (i.unit, "centre"),
            (figure(i.amount), "right"),
        ]
        for i in items
    ]
    _table_rows(pen, SCHEDULE_COLUMNS, rows, printed)

    exact = total(items)
    words = f"TOTAL AMOUNT (in words) {total_words(rounded(exact))}"
    word_lines = pen.wrap(words, 330, 8, "sans-bold")
    closing_lines = [line for text in closing for line in pen.wrap(text, RIGHT - LEFT - 10, 7.5)]
    needed = 30 + len(word_lines) * 10 + 16 + len(closing_lines) * 9.5
    if pen.room() < needed:
        pen.new_page()
        pen.table_top = pen.y  # type: ignore[attr-defined]
    y = pen.y - 16
    for k, line in enumerate(word_lines):
        pen.text(line, LEFT, y - k * 10, 8, "sans-bold" if k == 0 else "sans")
    pen.right(figure(exact), RIGHT, y + 4, 8, "sans-bold")
    pen.right("Rounded to Rs. :", RIGHT - 70, y - 10, 8, "sans-bold")
    pen.right(f"{rounded(exact)}.00", RIGHT, y - 10, 8, "sans-bold")
    printed += [figure(exact), f"{rounded(exact)}.00", " ".join(word_lines)]
    y -= max(len(word_lines), 2) * 10 + 20
    for text in closing:
        bold = text.endswith(":")
        for line in pen.wrap(text, RIGHT - LEFT - 10, 7.5 if not bold else 8.5,
                             "sans-bold" if bold else "sans"):  # fmt: skip
            pen.text(line, LEFT + (0 if bold else 6), y, 7.5 if not bold else 8.5,
                     "sans-bold" if bold else "sans")  # fmt: skip
            y -= 9.5
        y -= 3
    return pen.pages


def _specifications(pdf: pdfium.PdfDocument, writer: _Writer, items: list[Item], estimate: str,
                    work: str, printed: list[str]) -> list[Any]:  # fmt: skip
    with_spec = [i for i in items if i.specification]
    if not with_spec:
        return []
    pen = _Pages(pdf, writer, _spec_header(estimate, work))
    rows = [
        [(str(i.number), "centre"), (i.spec_code, "left"), (i.specification, "left")]
        for i in with_spec
    ]
    _table_rows(pen, SPEC_COLUMNS, rows, printed)
    return pen.pages


def draw_estimate_pages(
    items: list[Item],
    estimate_line: str,
    estimate_no: str,
    work: str,
    closing: list[str],
    watermark: str | None = None,
) -> Drawn:
    """Schedule B (and the specifications, if any row has one) as a separate PDF."""
    printed: list[str] = []
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument.new()
        writer = _Writer(pdf)
        try:
            pages = _schedule_b(pdf, writer, items, estimate_line, closing, printed)
            pages += _specifications(pdf, writer, items, estimate_no, work, printed)
            # draw on the same page handles the content went to, then save them
            for page in pages:
                if watermark:
                    writer.text(page, watermark, 120, 220, 54, "bold", gray=150, alpha=70,
                                angle=math.radians(45))  # fmt: skip
                page.gen_content()
            out = io.BytesIO()
            pdf.save(out)
            count = len(pdf)
        finally:
            writer.close()
            pdf.close()
    return Drawn(out.getvalue(), count, printed)


def splice(base: bytes, after_page: int, insert: bytes) -> bytes:
    """base with insert's pages placed after page `after_page` (1-based)."""
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(base)
        extra = pdfium.PdfDocument(insert)
        try:
            pdf.import_pages(extra, index=after_page)
            out = io.BytesIO()
            pdf.save(out)
        finally:
            extra.close()
            pdf.close()
    return out.getvalue()


def pick_pages(source: bytes, pages: list[int]) -> bytes:
    """A new PDF of some pages of source (1-based)."""
    with PDFIUM_LOCK:
        src = pdfium.PdfDocument(source)
        pdf = pdfium.PdfDocument.new()
        try:
            pdf.import_pages(src, pages=[p - 1 for p in pages])
            out = io.BytesIO()
            pdf.save(out)
        finally:
            src.close()
            pdf.close()
    return out.getvalue()
