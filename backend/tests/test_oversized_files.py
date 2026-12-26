"""Files made to exhaust the server: a page of 5 x 5 metres, a picture of 900 megapixels."""

import asyncio
import io
import struct
import zlib

import pypdfium2 as pdfium
import pytest
from PIL import Image

from app.modules.documents.jobs.inspect_document import inspect_bytes
from app.pipelines import pages


def one_page(width: float, height: float) -> bytes:
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(width, height)
    out = io.BytesIO()
    pdf.save(out)
    return out.getvalue()


def white_png(width: int, height: int) -> bytes:
    """A 1-bit PNG: tiny as a file, however big the picture."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(kind + body))
        return struct.pack(">I", len(body)) + kind + body + crc

    packer = zlib.compressobj()
    row = b"\0" * (1 + (width + 7) // 8)
    rows = b"".join(packer.compress(row) for _ in range(height)) + packer.flush()
    head = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", rows) + chunk(b"IEND", b"")


@pytest.mark.parametrize("size", [(14400, 14400), (14400, 10), (595, 842)])
def test_a_page_is_never_drawn_bigger_than_needed(
    size: tuple[float, float], monkeypatch: pytest.MonkeyPatch
) -> None:
    drawn: list[tuple[int, int]] = []
    real = pages._draw

    def seen(page: pdfium.PdfPage) -> Image.Image:
        image = real(page)
        drawn.append(image.size)
        return image

    monkeypatch.setattr(pages, "_draw", seen)
    data = one_page(*size)
    assert pages.page_picture(data, "application/pdf", 1)
    asyncio.run(asyncio.to_thread(pages.read_pages, data, "application/pdf", 1))
    assert len(drawn) == 2
    assert max(drawn[0]) <= pages.MAX_DRAWN_SIDE + 1
    if size == (595, 842):  # an ordinary page is drawn as before
        assert drawn[0] == (1190, 1684)


def test_a_picture_too_big_to_open_is_refused() -> None:
    result = inspect_bytes(white_png(12_000, 12_000), "image/png")
    assert result["readable"] is False
    assert inspect_bytes(white_png(4_000, 6_000), "image/png")["readable"] is True
