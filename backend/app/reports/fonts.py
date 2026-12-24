"""Text for the PDFs: English in the built-in Helvetica, Marathi in a Devanagari font.

Helvetica has no Marathi letters and would print black boxes. The Marathi font is installed in
the image (backend/Dockerfile) and its letters are joined by HarfBuzz. If either is missing, or
a letter is in neither font, `paragraph` raises NotPrintable: a wrong-looking official paper is
worse than none.
"""

import importlib.util
import re
from functools import cache
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.platypus import Paragraph

DEVANAGARI = "Devanagari"
DEVANAGARI_FILE = Path("/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf")

_MARATHI = re.compile(r"[\u0900-\u097f]")


class NotPrintable(ValueError):
    """The text has letters that the PDF's fonts do not have."""


@cache
def marathi_font() -> bool:
    """Registers the Marathi font, once. False if this machine can't draw Marathi."""
    if not DEVANAGARI_FILE.is_file() or importlib.util.find_spec("uharfbuzz") is None:
        return False
    try:
        pdfmetrics.registerFont(TTFont(DEVANAGARI, str(DEVANAGARI_FILE), shapable=True))
    except TTFError:
        return False
    # The font has one weight: bold and italic Marathi use it too.
    pdfmetrics.registerFontFamily(DEVANAGARI, DEVANAGARI, DEVANAGARI, DEVANAGARI, DEVANAGARI)
    return True


def _english(text: str) -> str:
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        raise NotPrintable from None
    return escape(text)


def _marathi(word: str) -> str:
    """The font has English letters and signs too, so "(विद्युत)," is all in the one font."""
    known = pdfmetrics.getFont(DEVANAGARI).face.charToGlyph
    if any(ord(letter) not in known for letter in word):
        raise NotPrintable
    return escape(word)


def paragraph(value: object, style: ParagraphStyle) -> Paragraph:
    """A paragraph of plain text (its markup is escaped), each word in a font with its letters."""
    text = str(value if value is not None else "").replace("₹", "Rs. ").replace("…", "...")
    if not _MARATHI.search(text):
        return Paragraph(_english(text) or "&nbsp;", style)
    if not marathi_font():
        raise NotPrintable
    # ReportLab joins letters only in a paragraph whose own font is the Marathi one, and not in
    # a word of two fonts: so that is the paragraph's font, and English words switch back.
    words = [
        _marathi(word)
        if _MARATHI.search(word)
        else f'<font name="{style.fontName}">{_english(word)}</font>'
        for word in text.split()
    ]
    marathi = ParagraphStyle(f"{style.name} mr", parent=style, fontName=DEVANAGARI, shaping=1)
    return Paragraph(" ".join(words), marathi)
