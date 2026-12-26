"""The text of a PDF page row by row, as a person sees it (for tables). No AI.

Kept apart from pages.py: that file is part of the key of every saved AI reading
(services/reuse.py), so a change there would make all of them be read again.
"""

from collections.abc import Collection

import pypdfium2 as pdfium

from app.core.pdfium import PDFIUM_LOCK


def page_rows(data: bytes, numbers: Collection[int]) -> dict[int, str]:
    """The text of these PDF pages row by row, as a person sees them. page_texts() follows the
    file's inner order, which can put a table's figures far from each other; here the pieces
    of text at the same height make one line, left to right."""
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            return {n: _rows(pdf[n - 1]) for n in numbers if 1 <= n <= len(pdf)}
        finally:
            pdf.close()


def _rows(page: pdfium.PdfPage) -> str:
    """(PDFIUM_LOCK held.)"""
    textpage = page.get_textpage()
    pieces: list[tuple[float, float, float, str]] = []  # middle height, left, size, text
    for index in range(textpage.count_rects()):
        left, bottom, right, top = textpage.get_rect(index)
        text = " ".join(textpage.get_text_bounded(left, bottom, right, top).split())
        if text:
            pieces.append(((bottom + top) / 2, left, top - bottom, text))
    pieces.sort(key=lambda p: -p[0])
    rows: list[tuple[float, list[tuple[float, str]]]] = []
    for middle, left, size, text in pieces:
        if rows and rows[-1][0] - middle <= max(2.5, 0.35 * size):
            rows[-1][1].append((left, text))
        else:
            rows.append((middle, [(left, text)]))
    return "\n".join(" ".join(text for _, text in sorted(row)) for _, row in rows)
