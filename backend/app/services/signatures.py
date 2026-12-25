"""Finding handwritten signatures on a page, and measuring how alike two of them are.

No AI: the picture of the page is searched for pen strokes (blue or violet ink) and for black
strokes next to words like "Director" or "Engineer". Rubber stamps, printed words and table
lines are left out as far as possible.

`likeness` compares LOOKS only. It can say that two signatures are the same picture or almost
the same; it can never say who signed, or that a signature is genuine. That is why every
signature needs an officer (app/services/signature_review.py). Measured on two real bids (191
signatures found): the same picture again gives 0.88-1.00, the same person signing again by hand
0.64-0.91, two different persons at most 0.76.
"""

import io
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image

from app.core.pdfium import PDFIUM_LOCK
from app.services.highlights import Word

SIDE = 2000  # pixels of the page's long side; every size below is in these pixels
LABEL = re.compile(
    r"^\W*(?:(?:directors?|proprietor|partner|engineer|secretary|registrar|chancellor|signature"
    r"|sign|notary|attested|witness|authori[sz]ed|signatory|contractor|representative|principal"
    r"|manager|officer|chairman|commissioner|president|accountants?|tenderer|bidder)\b"
    r"|(?:सही|स्वाक्षरी|सचिव|अध्यक्ष|अभियंता|अधिकारी|कुलसचिव|कुलगुरू|संचालक|नोटरी|ठेकेदार))",
    re.I,
)
NO_SIGNATURE = re.compile(r"no (?:handwritten )?signature|without signature", re.I)
A_SIGNATURE = re.compile(
    r"(?:signed|signature)s? (?:by|of|with|above|and|in|are|is)|blue signature", re.I
)
PRINTED = re.compile(r"[A-Za-z]{4,}|\d{3,}|[\u0900-\u097f]{3,}")

Picture = np.ndarray[Any, Any]


@dataclass
class Found:
    """One signature: its place in pixels, and its strokes (1 = ink)."""

    x: int
    y: int
    w: int
    h: int
    score: float
    label: str  # the word next to it: "Director"
    black: bool
    ink: Picture = field(repr=False)


# --- the page -----------------------------------------------------------------------------


def draw_page(data: bytes, content_type: str, number: int) -> Picture | None:
    """The page as it is shown to people, SIDE pixels long. None: there is no such page."""
    if content_type != "application/pdf":
        if number != 1:
            return None
        with Image.open(io.BytesIO(data)) as image:
            picture = image.convert("RGB")
    else:
        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(data)
            try:
                if not 1 <= number <= len(pdf):
                    return None
                page = pdf[number - 1]
                picture = (
                    page.render(scale=SIDE / max(page.get_size()), may_draw_forms=True)
                    .to_pil()
                    .convert("RGB")
                )
            finally:
                pdf.close()
    scale = SIDE / max(picture.size)
    if abs(scale - 1) > 0.01:
        size = (max(1, round(picture.width * scale)), max(1, round(picture.height * scale)))
        picture = picture.resize(size, Image.Resampling.LANCZOS)
    return np.asarray(picture)


def _strokes(rgb: Picture) -> tuple[Picture, Picture]:
    """(coloured pen, black), each 1 where there is ink, compared with the paper around it."""
    hue = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)[..., 0]
    small = cv2.resize(rgb, None, fx=0.125, fy=0.125, interpolation=cv2.INTER_AREA)
    paper = cv2.resize(cv2.medianBlur(small, 31), (rgb.shape[1], rgb.shape[0]))
    a = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.int16)
    b = cv2.cvtColor(paper, cv2.COLOR_RGB2LAB).astype(np.int16)
    darker = b[..., 0] - a[..., 0]
    colour = np.hypot(a[..., 1] - b[..., 1], a[..., 2] - b[..., 2])
    bluer = b[..., 2] - a[..., 2]
    pen = (colour >= 11) & (bluer >= 8) & (darker >= 12) & (hue >= 98) & (hue <= 159)
    black = (darker >= 60) & (colour < 24)
    return pen.astype(np.uint8), black.astype(np.uint8)


# --- rubber stamps ------------------------------------------------------------------------

Circle = tuple[float, float, float]


def _stamps(pen: Picture) -> list[Circle]:
    """The round stamps on the page: centre and radius."""
    small = cv2.resize(pen * 255, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (5, 5), 0)
    circles = cv2.HoughCircles(
        small, cv2.HOUGH_GRADIENT, 1.5, 45, param1=120, param2=62, minRadius=26, maxRadius=95
    )
    if circles is None:
        return []
    ys, xs = np.nonzero(pen)
    found: list[Circle] = []
    for x, y, r in (np.asarray(circles)[0] * 2)[:12]:
        away = np.hypot(xs - x, ys - y)
        on = (away > r * 0.93) & (away < r * 1.07)
        turn = (np.arctan2(ys[on] - y, xs[on] - x) + np.pi) / (2 * np.pi) * 48
        # Ink almost all the way round is not enough: the loops of a big signature with printed
        # words around it have that too, and the signature would be cut to pieces.
        if len(np.unique(turn.astype(int))) >= 30 and _has_ring(xs, ys, x, y, r):
            found.append((float(x), float(y), float(r) * 1.1))
    return found


def _has_ring(xs: Picture, ys: Picture, x: float, y: float, r: float) -> bool:
    """Is there a thin round line near this circle, as a stamp has? Its ink goes nearly all the
    way round, or much more of the ink lies on it than beside it. Measured on a bid of 304
    pages: stamps 0.89 or more round or 1.6 times the ink, words and signatures at most 0.86
    round with 1.5 times."""
    close = (np.abs(xs - x) < r * 1.3) & (np.abs(ys - y) < r * 1.3)
    xs, ys = xs[close], ys[close]
    for right in range(-8, 9, 4):
        for down in range(-8, 9, 4):
            away = np.hypot(xs - x - right, ys - y - down)
            band = (away > r * 0.8) & (away < r * 1.2)
            turn = np.arctan2(ys[band] - y - down, xs[band] - x - right)
            sector = ((turn + np.pi) / (2 * np.pi) * 72).astype(int) % 72
            beside = band.sum() / (np.pi * r * r * (1.2**2 - 0.8**2))
            for radius in np.arange(r * 0.88, r * 1.12, 2):
                on = np.abs(away[band] - radius) < 3
                around = len(np.unique(sector[on])) / 72
                if around >= 0.88:
                    return True
                if around >= 0.55 and on.sum() / (2 * np.pi * radius * 6) >= 1.55 * beside:
                    return True
    return False


def _outside(ink: Picture, x: int, y: int, stamps: Sequence[Circle]) -> Picture:
    out: Picture = ink.copy()
    ys, xs = np.nonzero(ink)
    for cx, cy, r in stamps:
        inside = np.hypot(xs + x - cx, ys + y - cy) < r
        out[ys[inside], xs[inside]] = 0
    return out


def _round_line(xs: Picture, ys: Picture) -> tuple[float, float, float, float, float] | None:
    """The circle most of the ink lies on: x, y, radius, share of the ink that is on it, and
    how much of the round has ink."""
    n = len(xs)
    if n < 150:
        return None
    rng = np.random.default_rng(7)  # always the same answer for the same page
    points = np.stack([xs, ys], 1).astype(np.float64)
    some = points[rng.integers(0, n, min(n, 700))]
    a, b, c = (points[rng.integers(0, n, 500)] for _ in range(3))
    d = 2 * (
        a[:, 0] * (b[:, 1] - c[:, 1])
        + b[:, 0] * (c[:, 1] - a[:, 1])
        + c[:, 0] * (a[:, 1] - b[:, 1])
    )
    ok = np.abs(d) > 400  # three points in a line make no circle
    a, b, c, d = a[ok], b[ok], c[ok], d[ok]
    if not len(d):
        return None
    aa, bb, cc = (a**2).sum(1), (b**2).sum(1), (c**2).sum(1)
    x = (aa * (b[:, 1] - c[:, 1]) + bb * (c[:, 1] - a[:, 1]) + cc * (a[:, 1] - b[:, 1])) / d
    y = (aa * (c[:, 0] - b[:, 0]) + bb * (a[:, 0] - c[:, 0]) + cc * (b[:, 0] - a[:, 0])) / d
    r = np.hypot(a[:, 0] - x, a[:, 1] - y)
    ok = (r >= 45) & (r <= 190)
    x, y, r = x[ok], y[ok], r[ok]
    if not len(r):
        return None
    away = np.hypot(some[:, 0][None] - x[:, None], some[:, 1][None] - y[:, None])
    best = int((np.abs(away - r[:, None]) < 2.6).sum(1).argmax())
    cx, cy, cr = float(x[best]), float(y[best]), float(r[best])
    on = np.abs(np.hypot(points[:, 0] - cx, points[:, 1] - cy) - cr) < 2.6
    turn = (np.arctan2(points[on, 1] - cy, points[on, 0] - cx) + np.pi) / (2 * np.pi) * 72
    return cx, cy, cr, float(on.mean()), len(np.unique(turn.astype(int))) / 72


def _is_stamp(radius: float, share: float, turn: float) -> bool:
    """A signature's own curves are small, or a short piece of a wide round."""
    return 58 <= radius <= 170 and (
        share >= 0.6
        or (share >= 0.25 and turn >= 0.42)
        or (share >= 0.2 and turn >= 0.9)
        or (radius <= 100 and share >= 0.4 and turn >= 0.2)
    )


def _without_stamp(found: Found) -> Found | None:
    """The signature without the stamp it touches. None if it was only (a part of) a stamp."""
    before = int(found.ink.sum())
    for again in range(3):
        ys, xs = np.nonzero(found.ink)
        circle = _round_line(xs, ys)
        if circle is None or not _is_stamp(*circle[2:]):
            enough = max(found.w, found.h) >= 58 and len(xs) >= max(130, 0.12 * before)
            return found if again == 0 or enough else None
        x, y, r = circle[:3]
        ink = found.ink.copy()
        inside = np.hypot(xs - x, ys - y) < r * 1.16
        ink[ys[inside], xs[inside]] = 0
        count, marks = cv2.connectedComponents(cv2.dilate(ink, np.ones((7, 7), np.uint8)))
        if count < 2:
            return None
        sizes = np.bincount(marks[ink > 0].astype(np.int64), minlength=count)
        part = ink * (marks == 1 + int(np.argmax(sizes[1:])))
        if int(part.sum()) < 130:
            return None
        _crop(found, part)
    return None


def _crop(found: Found, ink: Picture) -> None:
    """Make `ink`, drawn over the found box, the new strokes, with the box around them."""
    ys, xs = np.nonzero(ink)
    left, top = int(xs.min()), int(ys.min())
    found.ink = ink[top : int(ys.max()) + 1, left : int(xs.max()) + 1].astype(np.uint8)
    found.x, found.y = found.x + left, found.y + top
    found.h, found.w = found.ink.shape


# --- finding ------------------------------------------------------------------------------

Box = tuple[str, float, float, float, float]


def _pieces(mask: Picture, stamps: Sequence[Circle]) -> Iterator[tuple[int, int, Picture]]:
    """Connected strokes that could be handwriting: (x, y, ink)."""
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, marks, stats, _ = cv2.connectedComponentsWithStats(closed)
    for index in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[index])
        if area < 60 or w > 560 or h > 420 or not ((w >= 52 and h >= 20) or (h >= 60 and w >= 20)):
            continue
        ink = (marks[y : y + h, x : x + w] == index).astype(np.uint8) & mask[y : y + h, x : x + w]
        rest = _outside(ink, x, y, stamps) if stamps else ink
        if rest.sum() < ink.sum():
            n, parts, sizes, _ = cv2.connectedComponentsWithStats(rest)
            if n < 2:
                continue
            biggest = 1 + int(np.argmax(sizes[1:, 4]))
            left, top, w, h, area = (int(v) for v in sizes[biggest])
            if area < 120 or max(w, h) < 42:
                continue
            ink = (parts[top : top + h, left : left + w] == biggest).astype(np.uint8)
            x, y = x + left, y + top
        if _handwritten(ink):
            yield x, y, ink


def _handwritten(ink: Picture) -> bool:
    """Not a picture, a box of a table, a line."""
    h, w = ink.shape
    thick = 2 * float(cv2.distanceTransform(ink, cv2.DIST_L2, 3).max())
    if thick > 16 or ink.sum() / (w * h) > 0.46 or w > 12 * h or h > 7 * w:
        return False
    long_rows = ink.sum(1) > 0.8 * w
    long_columns = np.nonzero(ink.sum(0) > 0.8 * h)[0]
    if long_rows.any() and (len(long_columns) or h < 30):
        return False
    # The side of a box: a straight line along the edge of the strokes
    return not any(at < 0.08 * w or at > 0.92 * w for at in long_columns)


def _label_near(labels: Sequence[Box], x: int, y: int, w: int, h: int) -> str:
    near = []
    for text, left, top, right, bottom in labels:
        across = max(left - (x + w), x - right, 0)
        down = max(top - (y + h), y - bottom, 0)
        if across <= 90 and down <= 105:
            near.append((across + down, text))
    return min(near)[1] if near else ""


def _is_printed(boxes: Sequence[Box], x: int, y: int, w: int, h: int) -> bool:
    """The strokes are words that the text reader could read."""
    cover, said = 0.0, ""
    for text, left, top, right, bottom in boxes:
        across = min(x + w, right) - max(x, left)
        down = min(y + h, bottom) - max(y, top)
        if across > 0 and down > 0 and len(re.sub(r"\W", "", text)) >= 3 and bottom - top < 1.7 * h:
            cover += across * down / (w * h)
            said += text + " "
    return cover > 0.45 and PRINTED.search(said) is not None


def find_signatures(rgb: Picture, words: Sequence[Word], notes: str = "") -> list[Found]:
    """The signatures on a page (draw_page). `words`: what is printed on it and where;
    `notes`: what the AI wrote about the page, if it read it."""
    height, width = rgb.shape[:2]
    pen, black = _strokes(rgb)
    stamps = _stamps(pen)
    boxes = [
        (w.text, w.box[0] * width, w.box[1] * height, w.box[2] * width, w.box[3] * height)
        for w in words
    ]
    labels = [box for box in boxes if LABEL.match(box[0])]
    said_none = bool(NO_SIGNATURE.search(notes)) and not A_SIGNATURE.search(notes)
    found: list[Found] = []
    for mask, is_black in ((pen, False), (black, True)):
        pieces = list(_pieces(mask, stamps))
        for x, y, ink in pieces:
            h, w = ink.shape
            label = _label_near(labels, x, y, w, h)
            if is_black and (not label or max(w, h) < 70):
                continue
            score = 2.0 if label else 0.0
            score += 1.0 if ink.sum() / (w * h) <= 0.27 else 0.0  # thin, open strokes
            score += 0.5 if max(w, h) >= 85 else 0.0
            if _is_printed(boxes, x, y, w, h):
                score -= 3.0 if is_black else 1.5
            if said_none:
                score -= 3.0
            elif not notes or re.search(r"sign", notes, re.I):  # nothing speaks against it
                score += 0.5
            score -= 1.0 if len(pieces) > 14 else 0.0
            score -= 1.0 if is_black else 0.0
            if score >= 2:
                found.append(Found(x, y, w, h, score, label, is_black, ink))
    whole = []
    for one in _joined(found):
        if not one.black:
            _with_dots(one, pen, stamps)
        rest = _without_stamp(one)
        if rest is not None and (rest.h <= 3.4 * rest.w or rest.label):
            whole.append(rest)
    return sorted(whole, key=lambda f: (f.y, f.x))


def _joined(found: list[Found]) -> list[Found]:
    """Strokes that stand together are one signature."""
    out: list[Found] = []
    for one in sorted(found, key=lambda f: -f.score * f.w * f.h):
        for big in out:
            across = max(one.x - (big.x + big.w), big.x - (one.x + one.w))
            down = max(one.y - (big.y + big.h), big.y - (one.y + one.h))
            left, top = min(one.x, big.x), min(one.y, big.y)
            w = max(one.x + one.w, big.x + big.w) - left
            h = max(one.y + one.h, big.y + big.h) - top
            if across >= 16 or down >= 14 or w > 520 or h > 330:
                continue
            ink = np.zeros((h, w), np.uint8)
            for part in (one, big):
                y, x = part.y - top, part.x - left
                ink[y : y + part.h, x : x + part.w] |= part.ink
            big.x, big.y, big.w, big.h, big.ink = left, top, w, h, ink
            big.score = max(big.score, one.score)
            big.label = big.label or one.label
            break
        else:
            out.append(one)
    return out


def _with_dots(found: Found, pen: Picture, stamps: Sequence[Circle], room: int = 12) -> None:
    """Add the small strokes around it: dots, a line below."""
    top, left = max(0, found.y - room), max(0, found.x - room)
    ink = pen[top : found.y + found.h + room, left : found.x + found.w + room]
    ink = _outside(ink, left, top, stamps)
    if ink.sum() >= found.ink.sum():
        found.x, found.y = left, top
        _crop(found, ink)


# --- comparing ----------------------------------------------------------------------------

CANVAS = 280
ROOM = 40
NEAR = 4  # pixels of the canvas: strokes this close lie on each other
TOO_FAR = 7.0  # mean distance after the rough search: such a pair never ends up alike


def strokes_of(ink: Picture) -> Picture:
    """The strokes in one size, in the middle of a square, so that two can be compared."""
    ys, xs = np.nonzero(ink)
    ink = ink[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    h, w = ink.shape
    scale = (CANVAS - 2 * ROOM) / max(h, w)
    size = (max(8, round(w * scale)), max(8, round(h * scale)))
    fitted = cv2.resize(ink * 255, size, interpolation=cv2.INTER_AREA) > 70
    out = np.zeros((CANVAS, CANVAS), np.uint8)
    top, left = (CANVAS - size[1]) // 2, (CANVAS - size[0]) // 2
    out[top : top + size[1], left : left + size[0]] = fitted
    return out


def _shape(strokes: Picture) -> float:
    ys, xs = np.nonzero(strokes)
    return float(xs.max() - xs.min() + 1) / float(ys.max() - ys.min() + 1)


def likeness(a: Picture, b: Picture, at_least: float = 0.0) -> float:
    """How much of the strokes lie on each other after the best small move, turn and change of
    size: 1.0 is the same picture. 0.0 also stands for "less than `at_least`"."""
    if not a.any() or not b.any() or not 0.62 < _shape(a) / _shape(b) < 1.6:
        return 0.0
    one = _lies_on(a, b, at_least)
    return min(one, _lies_on(b, a, at_least)) if one and one >= at_least else 0.0


Move = tuple[float, float, float, float]  # size, turn, right, down


def _distance(strokes: Picture) -> Picture:
    return cv2.distanceTransform(1 - strokes, cv2.DIST_L2, 5)


def _lies_on(a: Picture, b: Picture, at_least: float) -> float:
    to_a = _distance(a)
    middle = np.array([CANVAS / 2, CANVAS / 2], np.float32)
    points = np.argwhere(b)[:, ::-1].astype(np.float32) - middle
    few = points[np.linspace(0, len(points) - 1, min(len(points), 250)).astype(int)]
    many = points[np.linspace(0, len(points) - 1, min(len(points), 900)).astype(int)]

    def away(at: Picture, move: Move) -> Picture:
        size, turn, right, down = move
        cos, sin = np.cos(turn) * size, np.sin(turn) * size
        moved = at @ np.array([[cos, sin], [-sin, cos]], np.float32) + middle + (right, down)
        spot = np.rint(moved).astype(int)
        inside = ((spot >= 0) & (spot < CANVAS)).all(1)
        out = np.full(len(at), 99.0)
        out[inside] = to_a[spot[inside, 1], spot[inside, 0]]
        return out

    def cost(at: Picture, move: Move) -> float:
        return float(np.minimum(away(at, move), 12).mean())

    tries = [
        (size, turn, right, down)
        for size in (0.9, 1.0, 1.1)
        for turn in (-0.12, 0.0, 0.12)
        for right in (-14.0, 0.0, 14.0)
        for down in (-14.0, 0.0, 14.0)
    ]
    best = min(tries, key=lambda move: cost(few, move))
    if at_least and cost(few, best) > TOO_FAR:
        return 0.0
    steps = (0.05, 0.06, 7.0, 7.0)
    for _ in range(5):
        for k in range(4):
            near = [best]
            for step in (-steps[k], steps[k]):
                changed = list(best)
                changed[k] += step
                near.append((changed[0], changed[1], changed[2], changed[3]))
            best = min(near, key=lambda move: cost(many, move))
        steps = (steps[0] / 1.8, steps[1] / 1.8, steps[2] / 1.8, steps[3] / 1.8)
    size, turn, right, down = best
    matrix = cv2.getRotationMatrix2D((CANVAS / 2, CANVAS / 2), -float(np.degrees(turn)), size)
    matrix[0, 2] += right
    matrix[1, 2] += down
    moved = cv2.warpAffine(b, matrix, (CANVAS, CANVAS), flags=cv2.INTER_NEAREST)
    covered = (_distance(moved)[a > 0] <= NEAR).mean()
    return float(min((away(many, best) <= NEAR).mean(), covered))
