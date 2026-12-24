"""Write a tender's values into the blank pages of an approved PDF template.

Three kinds of slot (see the template's YAML):
    write    put a value in a blank space (wrapped and, if needed, slightly smaller to fit)
    label    reprint fixed words that blanking damaged (e.g. "NAME OF WORK")
    replace  on a text page, find an old tender's figure, remove it and print the new one;
             the rest of that line is reprinted after it so nothing overlaps
    rewrite  find an old tender's text by its words (it may run over several lines and text
             pieces), remove it and print the new text in the same place, size and width.
             With page: all, every page that has it.

Everything else in the file is left as it is: standard clauses are never retyped.
Written text is real text, so the result stays searchable and can be checked afterwards.
"""

import ctypes
import io
import math
from dataclasses import dataclass
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as raw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject

from app.core.pdfium import PDFIUM_LOCK

MIN_SHRINK = 0.7  # a value may print down to 70% of its slot's size before it "doesn't fit"
RIGHT_MARGIN = 524.0  # text pages: lines end here
FONTS = {
    "regular": b"Times-Roman",
    "bold": b"Times-Bold",
    "sans": b"Helvetica",
    "sans-bold": b"Helvetica-Bold",
}


class FillError(ValueError):
    """A value can't be placed (too long for its space, or the template isn't as expected)."""

    def __init__(self, field: str | None, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class Inserted:
    field: str | None
    page: int
    text: str


def _wide(text: str) -> Any:
    data = (text + "\x00").encode("utf-16-le")
    return (ctypes.c_ushort * (len(data) // 2)).from_buffer_copy(data)


def object_text(obj: Any, textpage: Any) -> str:
    size = raw.FPDFTextObj_GetText(obj.raw, textpage.raw, None, 0)
    buffer = (ctypes.c_ushort * size)()
    raw.FPDFTextObj_GetText(obj.raw, textpage.raw, buffer, size)
    return bytes(buffer).decode("utf-16-le").rstrip("\x00")


def _key(obj: Any) -> int:
    return int(ctypes.cast(obj.raw, ctypes.c_void_p).value or 0)


class _Writer:
    """Prints new text, and remembers which of a page's own text pieces are to go.

    Nothing is removed through pdfium: removing makes it rewrite the whole page, and that
    can merge two of the page's fonts into one (seen on real DTPs: a row turned to boxes).
    Instead the page's original text-drawing commands are dropped afterwards (_drop_ops),
    and pdfium only ever adds to a page."""

    def __init__(self, pdf: pdfium.PdfDocument) -> None:
        self.pdf = pdf
        self.fonts = {k: raw.FPDFText_LoadStandardFont(pdf.raw, v) for k, v in FONTS.items()}
        self.originals: dict[int, dict[int, int]] = {}  # page -> {object: n-th text piece}
        self.dropped: dict[int, set[int]] = {}

    def remember(self, number: int, page: Any) -> None:
        if number not in self.originals:
            texts = [o for o in page.get_objects(max_depth=1) if o.type == raw.FPDF_PAGEOBJ_TEXT]
            self.originals[number] = {_key(o): i for i, o in enumerate(texts)}
            self.dropped[number] = set()

    def own_text(self, number: int, page: Any) -> list[Any]:
        """The page's original text pieces that are still there."""
        known, gone = self.originals[number], self.dropped[number]
        return [
            o
            for o in page.get_objects(max_depth=1)
            if o.type == raw.FPDF_PAGEOBJ_TEXT
            and known.get(_key(o), -1) not in gone
            and _key(o) in known
        ]

    def drop(self, number: int, obj: Any) -> None:
        self.dropped[number].add(self.originals[number][_key(obj)])

    def close(self) -> None:
        for font in self.fonts.values():
            raw.FPDFFont_Close(font)

    def _text_obj(self, text: str, size: float, font: str) -> Any:
        obj = raw.FPDFPageObj_CreateTextObj(self.pdf.raw, self.fonts[font], ctypes.c_float(size))
        raw.FPDFText_SetText(obj, _wide(text))
        return obj

    def _ink(self, text: str, size: float, font: str) -> float:
        obj = self._text_obj(text, size, font)
        left, right = ctypes.c_float(), ctypes.c_float()
        bottom, top = ctypes.c_float(), ctypes.c_float()
        raw.FPDFPageObj_GetBounds(obj, left, bottom, right, top)
        raw.FPDFPageObj_Destroy(obj)
        return right.value - left.value

    def width(self, text: str, size: float, font: str = "regular") -> float:
        """How far the pen moves while printing text (spaces included). pdfium only reports
        the inked box, so measure "I<text>I" and take away the width of "II"."""
        if not text:
            return 0.0
        return self._ink(f"I{text}I", size, font) - self._ink("II", size, font)

    def text(
        self,
        page: Any,
        text: str,
        x: float,
        y: float,
        size: float,
        font: str = "regular",
        gray: int = 0,
        alpha: int = 255,
        angle: float = 0.0,
    ) -> None:
        obj = self._text_obj(text, size, font)
        raw.FPDFPageObj_SetFillColor(obj, gray, gray, gray, alpha)
        cos, sin = math.cos(angle), math.sin(angle)
        raw.FPDFPageObj_Transform(obj, cos, sin, -sin, cos, x, y)
        raw.FPDFPage_InsertObject(page.raw, obj)

    def clear(
        self, page: Any, box: list[float], color: tuple[int, int, int] = (255, 255, 255)
    ) -> None:
        """Paint a box: white to hide what's under it, or yellow for a highlight."""
        x0, y0, x1, y1 = box
        rect = raw.FPDFPageObj_CreateNewRect(x0, y0, x1 - x0, y1 - y0)
        raw.FPDFPageObj_SetFillColor(rect, *color, 255)
        raw.FPDFPath_SetDrawMode(rect, raw.FPDF_FILLMODE_WINDING, False)
        raw.FPDFPage_InsertObject(page.raw, rect)

    def wrap(self, text: str, width: float, size: float, font: str = "regular") -> list[str]:
        lines: list[str] = []
        current = ""
        for word in text.split():
            trial = f"{current} {word}".strip()
            if current and self.width(trial, size, font) > width:
                lines.append(current)
                current = word
            else:
                current = trial
        if current:
            lines.append(current)
        return lines


def _render(slot: dict[str, Any], tokens: dict[str, str]) -> str:
    template = slot.get("text") or "{" + slot["field"] + "}"
    try:
        return str(template.format(**tokens)).strip()
    except KeyError as missing:
        raise FillError(slot.get("field"), f"No value for {missing}") from None


def _write(writer: _Writer, page: Any, slot: dict[str, Any], text: str) -> None:
    """Place text at slot["at"] (x, baseline of the first line), wrapping inside "width".
    A slot may give a "fallback" layout (e.g. two smaller lines) for text too long for it."""
    try:
        _write_one(writer, page, slot, text)
    except FillError:
        if "fallback" not in slot:
            raise
        _write_one(writer, page, {**slot, **slot["fallback"]}, text)


def _write_one(writer: _Writer, page: Any, slot: dict[str, Any], text: str) -> None:
    x, y = slot["at"]
    size = float(slot.get("size", 10))
    font = slot.get("font", "regular")
    width = slot.get("width")
    max_lines = int(slot.get("max_lines", 1))
    leading_ratio = float(slot.get("leading", size * 1.2)) / size

    # "first_x": the first line starts further right (after a label on the same line)
    first_x = float(slot.get("first_x", x))
    chosen: tuple[float, list[str]] | None = None
    trial_size = size
    while trial_size >= size * MIN_SHRINK - 1e-6:
        if width and first_x != x:
            lines = _hanging(writer, text, width, width - (first_x - x), trial_size, font)
        else:
            lines = writer.wrap(text, width, trial_size, font) if width else [text]
        if len(lines) <= max_lines and all(
            not width
            or writer.width(line, trial_size, font) <= width - (first_x - x if i == 0 else 0) + 0.5
            for i, line in enumerate(lines)
        ):
            chosen = (trial_size, lines)
            break
        trial_size -= 0.25
    if chosen is None:
        raise FillError(slot.get("field"), "Too long for its space in the document; shorten it")

    trial_size, lines = chosen
    leading = trial_size * leading_ratio
    for i, line in enumerate(lines):
        line_x = first_x if i == 0 else x
        if width and slot.get("align") == "center":
            line_x = x + (width - writer.width(line, trial_size, font)) / 2
        writer.text(page, line, line_x, y - i * leading, trial_size, font)


def _hanging(
    writer: _Writer, text: str, width: float, first: float, size: float, font: str
) -> list[str]:
    """Wrap with a shorter first line."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        room = first if not lines else width
        trial = f"{current} {word}".strip()
        if current and writer.width(trial, size, font) > room:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def _replace(writer: _Writer, page: Any, slot: dict[str, Any], text: str) -> str:
    """Swap an old figure on a text page for the new one; returns the line as reprinted."""
    textpage = page.get_textpage()
    number = int(slot["page"])
    objects = writer.own_text(number, page)
    texts = {id(o): object_text(o, textpage) for o in objects}
    found = [o for o in objects if slot["find"] in texts[id(o)]]
    if "near" in slot and len(found) > 1:
        # the same figure printed twice on the page: take the one at this spot
        nx, ny = slot["near"]
        found = [
            o for o in found
            if abs(o.get_bounds()[0] - nx) < 6 and abs(o.get_matrix().get()[5] - ny) < 6
        ]  # fmt: skip
    if len(found) != 1:
        raise FillError(
            slot.get("field"),
            f"Template page {slot['page']}: expected '{slot['find']}' once, found {len(found)}",
        )
    target = found[0]
    start_x = target.get_bounds()[0]
    _, _, _, scale, origin_x, origin_y = target.get_matrix().get()
    size = target.get_font_size() * abs(scale or 1)
    # the rest of the line: objects to the right on the same baseline
    line = sorted(
        (
            o
            for o in objects
            if o is target
            or (abs(o.get_matrix().get()[5] - origin_y) < 2.5 and o.get_bounds()[0] > start_x)
        ),
        key=lambda o: o.get_bounds()[0],
    )
    right = max(RIGHT_MARGIN, line[-1].get_bounds()[2])
    old_line = "".join(texts[id(o)] for o in line)
    prefix, _, suffix = old_line.partition(slot["find"])
    suffix = suffix.rstrip()

    # Keep the department's styling of the figure: bold, often on a yellow highlight.
    bold = raw.FPDFFont_GetWeight(target.get_font().raw) >= 600
    highlights = [o for o in page.get_objects() if _is_highlight(o, target.get_bounds())]
    for obj in line:
        writer.drop(number, obj)
    for mark in highlights:  # the old highlight fitted the old figure: white it out
        writer.clear(page, list(mark.get_bounds()))

    pieces = [(prefix, "regular"), (text, "bold" if bold else "regular"), (suffix, "regular")]
    if "font" in slot:  # the page's own font can't be read (embedded subset): say it here
        pieces = [(piece, slot["font"]) for piece, _ in pieces]
    available = right - origin_x
    trial = size
    while sum(writer.width(t, trial, f) for t, f in pieces if t) > available:
        trial -= 0.25
        if trial < size * MIN_SHRINK:
            raise FillError(slot.get("field"), "Too long for its line in the document")
    x = origin_x
    for index, (piece, font) in enumerate(pieces):
        if not piece:
            continue
        width = writer.width(piece, trial, font)
        if index == 1 and highlights:
            writer.clear(
                page,
                [x - 1, origin_y - trial * 0.25, x + width + 1, origin_y + trial * 0.85],
                color=(255, 255, 0),
            )
        writer.text(page, piece, x, origin_y, trial, font)
        x += width
    return prefix + text + suffix


def _is_highlight(obj: Any, near: tuple[float, float, float, float]) -> bool:
    if obj.type != raw.FPDF_PAGEOBJ_PATH:
        return False
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    if not raw.FPDFPageObj_GetFillColor(obj.raw, r, g, b, a):
        return False
    if not (r.value > 200 and g.value > 200 and b.value < 120):
        return False
    x0, y0, x1, y1 = obj.get_bounds()
    nx0, ny0, nx1, ny1 = near
    return bool(x0 < nx1 and nx0 < x1 and y0 < ny1 and ny0 < y1)


_SKIP = set(" \t\r\n\x02\xad\ufffe-")  # ignored when matching: spacing, hyphens


def _norm_chars(text: str) -> str:
    return "".join(c for c in text if c not in _SKIP)


def _reading_order(
    writer: _Writer, number: int, page: Any, x_range: list[float] | None
) -> list[tuple[Any, str]]:
    """The page's own text pieces line by line (top to bottom), left to right in a line."""
    textpage = page.get_textpage()
    pieces = []
    for obj in writer.own_text(number, page):
        text = object_text(obj, textpage)
        x0 = obj.get_bounds()[0]
        if not text.strip() or (x_range and not x_range[0] <= x0 <= x_range[1]):
            continue
        pieces.append((obj, text, obj.get_matrix().get()[5], x0))
    pieces.sort(key=lambda p: -p[2])
    lines: list[list[tuple[Any, str, float, float]]] = []
    for piece in pieces:
        x0, x1 = piece[0].get_bounds()[0], piece[0].get_bounds()[2]
        home = None
        for line in lines[-3:]:
            same_height = abs(line[0][2] - piece[2]) < 3
            # a piece lying over another one (a page header, a stamp) is not on its line
            overlaps = any(
                x0 < o.get_bounds()[2] - 0.5 and o.get_bounds()[0] + 0.5 < x1 for o, *_ in line
            )
            if same_height and not overlaps:
                home = line
        if home is None:
            lines.append([piece])
        else:
            home.append(piece)
    lines.sort(key=lambda line: -line[0][2])
    return [(o, t) for line in lines for o, t, _, _ in sorted(line, key=lambda p: p[3])]


def _rewrite(writer: _Writer, page: Any, slot: dict[str, Any], text: str) -> list[str]:
    """Every place the old text (slot "find") is on this page, rewritten as text."""
    number = int(slot["page"])
    pieces = _reading_order(writer, number, page, slot.get("x_range"))
    chars: list[str] = []
    owner: list[tuple[int, int]] = []
    for index, (_obj, piece) in enumerate(pieces):
        for position, char in enumerate(piece):
            if char not in _SKIP:
                chars.append(char)
                owner.append((index, position))
    joined = "".join(chars)
    wanted = _norm_chars(slot["find"])
    matches, start = [], joined.find(wanted)
    while wanted and start >= 0:
        matches.append(start)
        start = joined.find(wanted, start + len(wanted))
    shown = []
    for start in matches:
        first, first_pos = owner[start]
        if "near" in slot:  # the same text twice on the page: only the one at this spot
            nx, ny = slot["near"]
            obj = pieces[first][0]
            if abs(obj.get_bounds()[0] - nx) > 8 or abs(obj.get_matrix().get()[5] - ny) > 8:
                continue
        last, last_pos = owner[start + len(wanted) - 1]
        # hyphens the old text ends with belong to it (else "1180/-" leaves its "-" behind)
        tail = len(slot["find"]) - len(slot["find"].rstrip("-"))
        while tail and last_pos + 1 < len(pieces[last][1]) and pieces[last][1][last_pos + 1] == "-":
            last_pos += 1
            tail -= 1
        run = pieces[first : last + 1]
        prefix = pieces[first][1][:first_pos]
        suffix = pieces[last][1][last_pos + 1 :]
        objects = [o for o, _ in run]
        try:
            f"{prefix}{suffix}".encode("latin-1")
        except UnicodeEncodeError:
            # the words around it are in a script our fonts can't print (e.g. Marathi)
            raise FillError(
                slot.get("field"), f"Template page {slot['page']}: can't reprint '{slot['find']}'"
            ) from None
        baselines = sorted({round(o.get_matrix().get()[5], 1) for o in objects}, reverse=True)
        merged: list[float] = []
        for y in baselines:
            if not merged or merged[-1] - y >= 3:
                merged.append(y)
        top = objects[0].get_matrix().get()[5]
        first_x = objects[0].get_bounds()[0]
        later = [o for o in objects if top - o.get_matrix().get()[5] >= 3]
        x = min((o.get_bounds()[0] for o in later), default=first_x)
        right = slot.get("right") or max(o.get_bounds()[2] for o in objects)
        _, _, _, scale, _, _ = objects[0].get_matrix().get()
        size = slot.get("size") or objects[0].get_font_size() * abs(scale or 1)
        leading = (merged[0] - merged[-1]) / (len(merged) - 1) if len(merged) > 1 else size * 1.2
        for obj in objects:
            writer.drop(number, obj)
        full = f"{prefix}{text}{suffix}".strip()
        layout = {
            "field": slot.get("field"),
            "at": [x, top],
            "first_x": first_x,
            "width": right - x,
            "size": size,
            "leading": leading,
            "max_lines": len(merged) + int(slot.get("extra_lines", 0)),
            "font": slot.get("font", "regular"),
        }
        try:
            _write_one(writer, page, layout, full)
        except FillError:
            raise FillError(
                slot.get("field"), f"Too long for its space on page {slot['page']}; shorten it"
            ) from None
        shown.append(full)
    return shown


def _pages_with(pdf: pdfium.PdfDocument, find: str) -> list[int]:
    wanted = _norm_chars(find)
    return [
        i + 1
        for i in range(len(pdf))
        if wanted in _norm_chars(pdf[i].get_textpage().get_text_range())
    ]


def fill_pdf(
    blank: bytes,
    slots: list[dict[str, Any]],
    tokens: dict[str, str],
    watermark: str | None = None,
) -> tuple[bytes, list[Inserted]]:
    inserted: list[Inserted] = []
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(blank)
        writer = _Writer(pdf)
        try:
            touched: dict[int, Any] = {}
            expanded: list[dict[str, Any]] = []
            for slot in slots:
                if slot.get("page") != "all":
                    expanded.append(slot)
                    continue
                # an old text printed on many pages: every page that has it
                found = [n for n in _pages_with(pdf, slot["find"]) if n not in slot.get("skip", [])]
                if len(found) < int(slot.get("expect", 1)):
                    raise FillError(
                        slot.get("field"),
                        f"Template: '{slot['find']}' is on {len(found)} pages, expected "
                        f"at least {slot.get('expect', 1)}",
                    )
                expanded.extend({**slot, "page": n} for n in found)
            for slot in expanded:
                number = int(slot["page"])
                page = touched.get(number) or pdf[number - 1]
                touched[number] = page
                writer.remember(number, page)
                if "clear" in slot:
                    writer.clear(page, slot["clear"])
                if slot.get("kind") == "label":
                    _write(writer, page, slot, slot["text"])
                    continue
                text = _render(slot, tokens)
                if not text:
                    continue
                if slot.get("kind") == "rewrite":
                    done = _rewrite(writer, page, slot, text)
                    if not done:  # the old text is there, but not as one run we can replace
                        raise FillError(
                            slot.get("field"),
                            f"Template page {number}: could not place '{slot['find']}'",
                        )
                    for shown in done:
                        inserted.append(Inserted(slot.get("field"), number, shown))
                    continue
                if slot.get("kind") == "replace":
                    shown = _replace(writer, page, slot, text)
                else:
                    _write(writer, page, slot, text)
                    shown = text
                inserted.append(Inserted(slot.get("field"), number, shown))
            if watermark:
                for index in range(len(pdf)):
                    page = touched.get(index + 1) or pdf[index]
                    touched[index + 1] = page
                    writer.text(
                        page,
                        watermark,
                        120,
                        220,
                        54,
                        "bold",
                        gray=150,
                        alpha=70,
                        angle=math.radians(45),
                    )
            for page in touched.values():
                page.gen_content()
            out = io.BytesIO()
            pdf.save(out)
            dropped = {n: set(v) for n, v in writer.dropped.items() if v}
        finally:
            writer.close()
            pdf.close()
    filled = _restore_fonts(out.getvalue(), blank, sorted(touched))
    return _drop_ops(filled, blank, dropped), inserted


_SHOW = (b"Tj", b"TJ", b"'", b'"')


def _drop_ops(data: bytes, blank: bytes, dropped: dict[int, set[int]]) -> bytes:
    """Delete the n-th text-drawing commands of pages, as recorded by the writer. Each
    text piece pdfium sees is one such command, in the same order (checked on every
    template). Raises if the page's own commands are not as they were in the blank."""
    if not dropped:
        return data
    reader = PdfReader(io.BytesIO(data))
    original = PdfReader(io.BytesIO(blank))
    writer = PdfWriter(clone_from=reader)
    for number, gone in dropped.items():
        page = writer.pages[number - 1]
        source, content = original.pages[number - 1].get_contents(), page.get_contents()
        if source is None or content is None:
            raise FillError(None, f"Page {number} has no text to remove")
        before = [(operands, op) for operands, op in source.operations if op in _SHOW]
        kept, seen = [], 0
        for operands, op in content.operations:
            if op in _SHOW:
                if seen < len(before) and repr(before[seen][0]) != repr(operands):
                    raise FillError(None, f"Page {number} was rewritten; can't remove old text")
                seen += 1
                if seen - 1 in gone:
                    continue
            kept.append((operands, op))
        if seen < len(before):
            raise FillError(None, f"Page {number}: its text commands are not as expected")
        content.operations = kept
        page.replace_contents(content)
    result = io.BytesIO()
    writer.write(result)
    return result.getvalue()


def _restore_fonts(filled: bytes, blank: bytes, pages: list[int]) -> bytes:
    """pdfium replaces a rewritten page's font list with its own, dropping fonts the page's
    original drawing still names (harmless on screen, but strict PDF checkers complain).
    Put those entries back."""
    original = PdfReader(io.BytesIO(blank))
    output = PdfWriter(clone_from=PdfReader(io.BytesIO(filled)))
    changed = False
    for number in pages:
        page, source = output.pages[number - 1], original.pages[number - 1]
        old_fonts = source.get("/Resources", {}).get("/Font")
        if not old_fonts:
            continue
        old_fonts = old_fonts.get_object()
        resources = page["/Resources"].get_object()
        assert isinstance(resources, DictionaryObject)
        fonts = resources.setdefault(NameObject("/Font"), DictionaryObject()).get_object()
        content = page.get_contents()
        data = content.get_data() if content is not None else b""
        for name, ref in old_fonts.items():
            if name not in fonts and name.encode() in data:
                fonts[NameObject(name)] = output._add_object(ref.get_object().clone(output))
                changed = True
    if not changed:
        return filled
    result = io.BytesIO()
    output.write(result)
    return result.getvalue()


def pdf_text(data: bytes) -> list[str]:
    """Text of each page (for checking what was written)."""
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            return [pdf[i].get_textpage().get_text_range() for i in range(len(pdf))]
        finally:
            pdf.close()
