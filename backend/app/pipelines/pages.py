"""Turning a file into pages the model can read.

Typed PDF page  -> its text (cheap: a few hundred tokens); for labelling, also a picture of
                   it if it has a signature, stamp, photo or other picture its text cannot show
Scanned page    -> a PNG picture of the page (the model reads it like a person would)
JPEG/PNG upload -> one picture

Text is preferred because it is exact and costs much less than an image. A page counts as
"typed" when it has at least MIN_TEXT_CHARS characters of real text.
"""

import asyncio
import io
import re
import threading
from collections.abc import AsyncGenerator, Collection, Iterator
from dataclasses import dataclass
from typing import Any

import pypdfium2 as pdfium
from PIL import Image as PILImage

from app.core.pdfium import PDFIUM_LOCK

MIN_TEXT_CHARS = 50
# A page is blank when it has no text and at most this share of dark pixels: dust and speckle
# only. One short word ("Index") is about 0.04%, so a separator sheet with a heading is sent.
BLANK_INK_SHARE = 0.0001
DARK = 160  # 0 = black, 255 = white
MARGIN = 0.04  # a border this wide (each side) is ignored: scanner shadows sit there
SCAN_SHARE = 0.5  # a picture this big under a page's text makes it a scan
# Smaller pictures on a typed page are lines, bullets and dots; bigger ones can be a signature,
# stamp, seal, photo or QR code, which the page's text does not show.
PICTURE_SHARE = 0.001
RENDER_SCALE = 2.0  # 72 dpi x 2 = 144 dpi: readable stamps and small print
MAX_IMAGE_SIDE = 2000  # pixels; bigger costs more without reading better
# A page is never drawn bigger than this (pixels, longest side), whatever paper size the file
# claims: one page of 5 x 5 metres would take gigabytes and stop the whole server. An A0 sheet
# is still drawn at more than twice the size it is then shrunk to.
MAX_DRAWN_SIDE = 5000
# An uploaded picture above twice this many pixels is refused (Pillow's own check). 120
# megapixels is more than a phone camera or a 600 dpi A3 scan makes.
PILImage.MAX_IMAGE_PIXELS = 60_000_000
HALVES_OVERLAP = 0.06  # a page looked at again in two halves: they share this much


@dataclass(frozen=True)
class Page:
    number: int  # 1-based, as people count pages
    text: str | None = None
    png: bytes | None = None
    # The text is the page's own typed text: not garbled, and no page-sized picture under it
    # (a scan with a hidden OCR layer has one, and OCR text can be wrong).
    own_text: bool = False
    # A typed page that also has pictures (signature, stamp, photo...), drawn as well because
    # its text alone does not show them. Only when asked for (stream_pages show_pictures,
    # which also draws a scan with an OCR layer).
    pictures: bool = False

    @property
    def source(self) -> str:
        return "text" if self.text is not None else "image"


def halves(png: bytes, overlap: float = HALVES_OVERLAP) -> list[bytes]:
    """The top and bottom half of a page picture, overlapping a little so no line is cut.
    A model shrinks a big picture to about 1.15 megapixels: a whole page loses detail, each
    half (about 1 megapixel) is seen as it is."""
    image = PILImage.open(io.BytesIO(png))
    width, height = image.size
    middle, extra = height // 2, int(height * overlap / 2)
    boxes = [(0, 0, width, middle + extra), (0, middle - extra, width, height)]
    return [_to_png(image.crop(box)) for box in boxes]


TURNS = {"clockwise": -90, "anticlockwise": 90, "upside_down": 180}  # PIL: positive = anticlockwise


def turned(png: bytes, turn: str) -> bytes:
    """A page picture turned upright: `turn` says which way (a key of TURNS)."""
    image = PILImage.open(io.BytesIO(png))
    return _to_png(image.rotate(TURNS[turn], expand=True))


def _draw(page: pdfium.PdfPage) -> PILImage.Image:
    scale = min(RENDER_SCALE, MAX_DRAWN_SIDE / max(*page.get_size(), 1))
    image: PILImage.Image = page.render(scale=scale).to_pil()
    return image


def _to_png(image: PILImage.Image) -> bytes:
    image = image.convert("RGB")
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))  # shrinks only, keeps proportions
    buffer = io.BytesIO()
    # No optimize=True: the same pixels (PNG is lossless) in a file 3-5% bigger, written 3-4
    # times faster (0.3-0.7 s a page saved on a scan).
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def page_picture(data: bytes, content_type: str, number: int, kind: str = "JPEG") -> bytes | None:
    """One page as a picture, a JPEG for a person to look at; None if there is no such page."""
    if content_type.startswith("image/"):
        if number != 1:
            return None
        image: PILImage.Image = PILImage.open(io.BytesIO(data))
    else:
        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(data)
            try:
                if not 1 <= number <= len(pdf):
                    return None
                image = _draw(pdf[number - 1])
            finally:
                pdf.close()
    image = image.convert("RGB")
    image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buffer = io.BytesIO()
    image.save(buffer, format=kind, quality=85)
    return buffer.getvalue()


def ink_share(png: bytes) -> float:
    """The share of dark pixels on a page picture, its border left out."""
    image = PILImage.open(io.BytesIO(png)).convert("L")
    width, height = image.size
    dx, dy = int(width * MARGIN), int(height * MARGIN)
    inner = image.crop((dx, dy, width - dx, height - dy))
    histogram = inner.histogram()
    total = sum(histogram)
    return sum(histogram[:DARK]) / total if total else 0.0


def is_blank(page: Page) -> bool:
    """No text at all, and (nearly) no ink. Conservative: when in doubt the page is sent."""
    if page.text is not None or page.png is None:
        return False
    return ink_share(page.png) <= BLANK_INK_SHARE


def set_aside(pages: list[Page]) -> dict[int, int | None]:
    """Pages the AI need not see: page number -> None for a blank page, or the number of an
    earlier page with exactly the same content (the same text, or a byte-identical picture).
    Nothing "similar" counts: two scans of one paper always differ, so only true copies
    (the same page put into the file twice) are found."""
    aside: dict[int, int | None] = {}
    seen = Seen()
    for page in pages:
        if seen.aside(page):
            aside[page.number] = seen.copy_of(page)
    return aside


class Seen:
    """set_aside() one page at a time, for pages that arrive one by one."""

    def __init__(self) -> None:
        self._first: dict[tuple[str | None, bytes | None], int] = {}

    def aside(self, page: Page) -> bool:
        """Is this page blank or a copy of an earlier one? (Remembers it if not.)"""
        if is_blank(page):
            return True
        return self._first.setdefault((page.text, page.png), page.number) != page.number

    def copy_of(self, page: Page) -> int | None:
        """The earlier page this one copies; None for a blank page."""
        return None if is_blank(page) else self._first[(page.text, page.png)]


def _scanned(page: pdfium.PdfPage) -> bool:
    """Is there a picture covering at least half the page? Then any text is an OCR layer
    on a scan. (Called with PDFIUM_LOCK held.)"""
    width, height = page.get_size()
    for picture in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = picture.get_bounds()
        if (right - left) * (top - bottom) >= SCAN_SHARE * width * height:
            return True
    return False


def _has_pictures(page: pdfium.PdfPage) -> bool:
    """Does a typed page show a picture bigger than a line or a dot? (PDFIUM_LOCK held.)"""
    width, height = page.get_size()
    for picture in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = picture.get_bounds()
        if (right - left) * (top - bottom) >= PICTURE_SHARE * width * height:
            return True
    return False


def is_garbled(text: str) -> bool:
    """Old Marathi fonts, and some PDF makers, leave accented letters where Marathi was."""
    odd = sum("\u00a1" <= ch <= "\u024f" for ch in text)
    return odd >= 20


def page_texts(data: bytes, first: int, last: int) -> dict[int, str]:
    """The text layer of PDF pages first..last ("" for a scan), without drawing any: cheap."""
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            stop = min(len(pdf), last)
            return {
                index + 1: pdf[index].get_textpage().get_text_range().strip()
                for index in range(first - 1, stop)
            }
        finally:
            pdf.close()


def choose_pages(texts: dict[int, str], words: list[str], limit: int) -> list[int]:
    """At most `limit` of the pages in `texts` to read for a document's facts: all of them if
    they fit; else the first (heading, holder) and the last (signature, date), then the pages
    with most of `words` (ties: the earlier page). Sorted."""
    numbers = sorted(texts)
    if len(numbers) <= limit:
        return numbers
    patterns = [re.compile(rf"\b{re.escape(word)}\b") for word in words]

    def found(number: int) -> int:
        text = " ".join(texts[number].lower().split())
        return sum(1 for pattern in patterns if pattern.search(text))

    middle = sorted(numbers[1:-1], key=lambda number: (-found(number), number))
    return sorted({numbers[0], numbers[-1], *middle[: max(limit - 2, 0)]})[:limit]


def pages_to_read(
    data: bytes,
    first: int,
    last: int,
    limit: int,
    words: list[str],
    notes: list[dict[str, Any]] | None = None,
) -> set[int] | None:
    """For a PDF document on pages first..last longer than `limit`, the pages to read for its
    facts (choose_pages), judged by the file's page notes (`documents.page_notes["pages"]`,
    which describe scans too) or else the text layer. None: short, read it from the start."""
    if last - first + 1 <= limit:
        return None
    texts = page_texts(data, first, last)
    for row in notes or []:
        if row.get("page") in texts and row.get("notes"):
            texts[row["page"]] = str(row["notes"])
    return set(choose_pages(texts, words, limit))


def read_pages(
    data: bytes,
    content_type: str,
    max_pages: int,
    *,
    first: int = 1,
    last: int | None = None,
    show_garbled: bool = False,
    only: Collection[int] | None = None,
) -> list[Page]:
    """Pages first..last of a PDF (or the one page of a picture), at most `max_pages`;
    with `only`, just those page numbers among them."""
    return list(
        _pages(data, content_type, max_pages, first=first, last=last,
               show_garbled=show_garbled, only=only)
    )  # fmt: skip


def _pages(
    data: bytes,
    content_type: str,
    max_pages: int,
    *,
    first: int = 1,
    last: int | None = None,
    show_garbled: bool = False,
    show_pictures: bool = False,
    only: Collection[int] | None = None,
) -> Iterator[Page]:
    """read_pages() one page at a time."""
    if content_type.startswith("image/"):
        yield Page(number=1, png=_to_png(PILImage.open(io.BytesIO(data))))
        return
    if content_type != "application/pdf":
        return

    # pdfium (the C library underneath) is not thread-safe: two threads using it at once
    # crash the whole process with no Python error. The lock lets one thread in at a time.
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            indexes = range(first - 1, min(len(pdf), last or len(pdf)))
            chosen = [i for i in indexes if only is None or i + 1 in only][:max_pages]
            for index in chosen:
                page = pdf[index]
                text = page.get_textpage().get_text_range().strip()
                typed = len(text) >= MIN_TEXT_CHARS
                garbled = typed and is_garbled(text)
                own = typed and not garbled and not _scanned(page)
                pictures = own and show_pictures and _has_pictures(page)
                # A scan with an OCR layer: OCR jumbles tables and misreads figures, so for
                # labelling the AI sees the picture too, not only the OCR text.
                ocr = typed and not garbled and not own
                png = None
                if not typed or (show_garbled and garbled) or pictures or (show_pictures and ocr):
                    png = _to_png(_draw(page))
                yield Page(index + 1, text if typed else None, png, own, pictures)
        finally:
            pdf.close()


async def stream_pages(
    data: bytes,
    content_type: str,
    max_pages: int,
    *,
    show_garbled: bool = False,
    show_pictures: bool = False,
) -> AsyncGenerator[Page]:
    """read_pages(), each page handed on as soon as it is drawn: the AI can start on the first
    pages while a long scan is still being drawn (one thread draws; pdfium allows no more).
    Stopping early (or an error) stops the drawing at the next page."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Page | BaseException | None] = asyncio.Queue()
    stop = threading.Event()

    def draw() -> None:
        try:
            for page in _pages(
                data,
                content_type,
                max_pages,
                show_garbled=show_garbled,
                show_pictures=show_pictures,
            ):
                if stop.is_set():
                    return
                loop.call_soon_threadsafe(queue.put_nowait, page)
        except BaseException as exc:  # handed to the reader, raised there
            loop.call_soon_threadsafe(queue.put_nowait, exc)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    drawing = loop.run_in_executor(None, draw)
    try:
        while (item := await queue.get()) is not None:
            if isinstance(item, BaseException):
                raise item
            yield item
    finally:
        stop.set()
        await drawing  # never leave the thread holding pdfium behind
