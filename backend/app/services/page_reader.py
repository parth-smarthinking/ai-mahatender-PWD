"""The second text reader for scans: RapidOCR (PP-OCR models), on our own server.

Tesseract is quick and reads clean pages well. This one is slower, but also reads what
Tesseract can't: a PAN card on a dark photo, small figures in a table, handwritten numbers on
a Marathi licence. It is only asked when Tesseract did not find something
(app/services/highlights.py). The models are files in the image: no page leaves the server.
"""

import gc
import io
import logging
from functools import lru_cache
from threading import Lock
from typing import Any

import numpy as np
from PIL import Image

from app.core.config import get_settings

log = logging.getLogger(__name__)

Box = tuple[float, float, float, float]  # left, top, right, bottom: shares (0-1) of the picture
Line = list[tuple[str, Box]]  # the words of one line

THREADS = 4  # for one page; the rest of the API needs the processor too
SIDEWAYS = 0.6  # this share of the lines standing upright: the page lies on its side
_one_page = Lock()  # a reader keeps settings of the page it is reading


@lru_cache
def _reader(marathi: bool) -> Any:
    """None if it is not installed: the page is then only read by Tesseract."""
    try:
        from rapidocr import LangRec, OCRVersion, RapidOCR
    except ImportError as exc:
        log.warning("RapidOCR is not available: %s", exc)
        return None
    params: dict[str, Any] = {
        "Global.log_level": "warning",
        "EngineConfig.onnxruntime.intra_op_num_threads": THREADS,
    }
    model = get_settings().ocr_marathi_model
    if marathi:
        if not model.is_file():
            log.warning("no Marathi model at %s: only English is read", model)
            return _reader(False)
        params |= {
            "Rec.lang_type": LangRec.DEVANAGARI,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
            "Rec.model_path": str(model),
        }
    return RapidOCR(params=params)


def forget_models() -> None:
    """Give back the memory of the models (some 500 MB in every worker process)."""
    _reader.cache_clear()
    gc.collect()


def read_lines(picture: bytes, marathi: bool) -> list[Line] | None:
    """The lines of a page picture, each word with its place; None if it could not be read."""
    try:
        reader = _reader(marathi)
        if reader is None:
            return None
        image = Image.open(io.BytesIO(picture)).convert("RGB")
        with _one_page:
            lines, sure, upright = _read(reader, image)
            if upright >= SIDEWAYS:  # a card scanned on its side: turned until it can be read
                for turn in (90, 270):
                    turned, surer, _ = _read(reader, image.rotate(turn, expand=True))
                    if surer > sure:
                        sure = surer
                        lines = [[(t, turn_back(box, turn)) for t, box in line] for line in turned]
        return lines
    except Exception:  # no mark is better than no page
        log.exception("RapidOCR could not read a page picture")
        return None


def _read(reader: Any, image: Image.Image) -> tuple[list[Line], float, float]:
    """The lines, how much was read surely, and the share of the lines that stand upright."""
    pixels = np.asarray(image)[:, :, ::-1]  # it expects blue, green, red
    result = reader(pixels, return_word_box=True)
    if result.boxes is None or not result.txts:
        return [], 0.0, 0.0
    lines: list[Line] = []
    tall = 0
    for n, (text, corners) in enumerate(zip(result.txts, result.boxes, strict=True)):
        box = _share(corners, image)
        width, height = (box[2] - box[0]) * image.width, (box[3] - box[1]) * image.height
        tall += height > 1.5 * width
        words = result.word_results[n] if n < len(result.word_results or ()) else ()
        found = [(str(w[0]), _share(w[2], image)) for w in words if w[2] is not None]
        whole = "".join("".join(t for t, _ in found).split()) == "".join(text.split())
        lines.append(found if whole else split_line(text, box))
    sure = sum(len(t) * s for t, s in zip(result.txts, result.scores, strict=True))
    return lines, float(sure), tall / len(lines)


def _share(corners: Any, image: Image.Image) -> Box:
    x = [float(p[0]) / image.width for p in corners]
    y = [float(p[1]) / image.height for p in corners]
    return min(x), min(y), max(x), max(y)


def split_line(text: str, box: Box) -> Line:
    """The words of a line that came without their own places: shared out by their letters."""
    left, top, right, bottom = box
    letter = (right - left) / max(len(text), 1)
    words: Line = []
    at = 0
    for word in text.split():
        at = text.index(word, at)
        start = left + at * letter
        words.append((word, (start, top, start + len(word) * letter, bottom)))
        at += len(word)
    return words


def turn_back(box: Box, turn: int) -> Box:
    """A place on the picture turned `turn` degrees to the left, on the picture as it was."""
    left, top, right, bottom = box
    if turn == 90:
        return 1 - bottom, left, 1 - top, right
    return top, 1 - right, bottom, 1 - left
