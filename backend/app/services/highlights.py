"""Where on a page are the words a value was read from? For the yellow marks in the viewer.

The AI saves every value with its page and the words it read (the quote), but not the place.
Code finds the place, without the AI: in the page's own text or, on a scan, with Tesseract and
then RapidOCR, text readers that run on our own server. A place is given only if the words there
match: a mark in the wrong place is worse than none, so a page too faint to read gets no mark.
"""

import asyncio
import csv
import io
import logging
import os
import re
import subprocess
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from ctypes import c_int
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import groupby, pairwise, product
from typing import Any, Literal

import pypdfium2 as pdfium

from app.ai.pages import page_picture
from app.core.config import get_settings
from app.core.pdfium import PDFIUM_LOCK
from app.services.page_reader import read_lines

log = logging.getLogger(__name__)

Box = tuple[float, float, float, float]  # left, top, right, bottom: shares (0-1) of the page

MIN_LETTERS = 3  # shorter words are found everywhere on a page
SHORT = 12  # words this short must match almost exactly
SURE_SHORT, SURE = 0.9, 0.8  # how much of the words must match
WORD_SHARE = 0.6  # how much of one word must match for it to begin or end a mark
GRID = 100_000  # pdfium gives places as whole numbers on a page this big
OCR_SECONDS = 40
# Pages read side by side: at most half the processor, the rest of the app needs it too
OCR_AT_ONCE = min(4, max(1, (os.cpu_count() or 2) // 2))
LEAST_SAID, CLEARLY_SAID = 9, 16  # letters of a phrase that a sentence and a page share
MOST_PARTS = 20  # amounts of one table that are looked for
LOOK_ALIKE = str.maketrans("oil", "011")  # a scan's "O" and "0", "I" and "1" look the same
MONTHS = (
    *("January", "February", "March", "April", "May", "June", "July"),
    *("August", "September", "October", "November", "December"),
)
DEVANAGARI = re.compile(r"[\u0900-\u097f]")
# Words of a title that say nothing about the document, and may be missing in its heading
SMALL = frozenset(
    ("a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with")
)
NOT_TELLING = SMALL | {"copy", "form", "no", "page", "pages", "year"}


@dataclass(frozen=True)
class Word:
    text: str
    box: Box
    line: int


def _letters(text: str) -> str:
    """Only its letters and digits; "४८०६३" is the number 48063."""
    kept = (ch for ch in text.casefold() if ch.isalnum())
    return "".join(str(unicodedata.decimal(ch, ch)) for ch in kept)


def _around(boxes: Iterable[Box]) -> Box:
    left, top, right, bottom = zip(*boxes, strict=True)
    return min(left), min(top), max(right), max(bottom)


# --- the words of a page ------------------------------------------------------------------


def text_words(data: bytes, number: int) -> list[Word]:
    """The words of a PDF page's text layer; [] for a scan without one."""
    words: list[Word] = []
    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            if not 1 <= number <= len(pdf):
                return []
            page = pdf[number - 1]
            text = page.get_textpage()

            def on_page(x: float, y: float) -> tuple[float, float]:
                """As the page is shown: turned and cropped the way the viewer draws it."""
                across, down = c_int(), c_int()
                pdfium.raw.FPDF_PageToDevice(page, 0, 0, GRID, GRID, 0, x, y, across, down)
                return across.value / GRID, down.value / GRID

            letters, boxes, line = "", [], 0
            for index in range(text.count_chars() + 1):
                code = 0
                if index < text.count_chars():
                    code = pdfium.raw.FPDFText_GetUnicode(text, index)
                ch = chr(code) if code else " "
                if not ch.isspace():
                    left, bottom, right, top = text.get_charbox(index)
                    (x1, y1), (x2, y2) = on_page(left, bottom), on_page(right, top)
                    boxes.append((min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
                    letters += ch
                    continue
                if letters:
                    words.append(Word(letters, _around(boxes), line))
                    letters, boxes = "", []
                line += ch == "\n"
        finally:
            pdf.close()
    return words


def ocr_words(picture: bytes, languages: str) -> list[Word] | None:
    """The words Tesseract reads on a page picture; None if it is not installed or fails."""
    try:
        done = subprocess.run(
            [get_settings().tesseract_cmd, "stdin", "stdout", "-l", languages, "tsv"],
            input=picture,
            capture_output=True,
            timeout=OCR_SECONDS,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},  # its own threads only get in the way
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("no text could be read from a page picture: %s", exc)
        return None
    return read_tsv(done.stdout.decode("utf-8", "replace"))


def read_tsv(table: str) -> list[Word]:
    """Tesseract's table: its first row is the page, and each word has its line and place."""
    words: list[Word] = []
    width = height = 0
    lines: dict[tuple[str, ...], int] = {}
    for row in csv.DictReader(io.StringIO(table), delimiter="\t", quoting=csv.QUOTE_NONE):
        left, top, wide, high = (int(row[k]) for k in ("left", "top", "width", "height"))
        if row["level"] == "1":
            width, height = wide, high
        text = (row["text"] or "").strip()
        if row["level"] != "5" or not text or not width or not height:
            continue
        line = lines.setdefault((row["block_num"], row["par_num"], row["line_num"]), len(lines))
        box = (left / width, top / height, (left + wide) / width, (top + high) / height)
        words.append(Word(text, box, line))
    return words


# --- finding a value's words among them ----------------------------------------------------


def find_words(words: list[Word], wanted: str) -> list[Box]:
    """The place of `wanted` among a page's words, one box per line; [] if it is not there.
    A few letters read differently are allowed."""
    target = _letters(wanted)
    if len(target) < MIN_LETTERS:
        return []
    letters = [_letters(word.text) for word in words]
    text = "".join(letters)
    owner = [index for index, word in enumerate(letters) for _ in word]  # letter -> its word
    starts = [i for i in range(len(owner)) if i == 0 or owner[i] != owner[i - 1]]
    same = _exact(text, target, owner) or _close(text, target, starts)
    if not same:
        return []
    letters_found = Counter(owner[at] for at in same)
    first, last = min(letters_found), max(letters_found)
    boxes = []
    for _, line in groupby(range(first, last + 1), key=lambda i: words[i].line):
        # From the line's first matching word to its last: a label beside the text ("Subject :-")
        # is read as part of the line, but is not marked.
        matching = [i for i in line if letters_found[i] >= WORD_SHARE * max(len(letters[i]), 1)]
        if matching:
            boxes.append(_around(words[i].box for i in range(matching[0], matching[-1] + 1)))
    return boxes


def find_value(words: list[Word], value: str, inside: Sequence[Box] = ()) -> list[Box]:
    """The place of a value itself, first among the words already found for it (`inside`).

    A value with digits must be there exactly, in one of the ways it can be written: another
    amount or date that looks almost the same must never be marked."""
    near = [word for word in words if any(_covers(box, word.box) for box in inside)]
    for some in (near, words):
        for way in ways_to_write(value):
            boxes = _number(some, way) if re.search(r"\d", way) else find_words(some, way)
            if boxes:
                return boxes
    return []


def _covers(box: Box, word: Box) -> bool:
    across, down = (word[0] + word[2]) / 2, (word[1] + word[3]) / 2
    return box[0] <= across <= box[2] and box[1] <= down <= box[3]


def ways_to_write(value: str) -> list[str]:
    """2029-11-28 is "28/11/2029" or "28 Nov 2029" on paper, and 81600 is "81,600.00".
    Signs and spaces don't matter here: only letters and digits are compared."""
    value = value.strip()
    if re.match(r"\d{4}-\d\d-\d\d(T|$)", value):
        try:
            day = date.fromisoformat(value[:10])
        except ValueError:
            return [value]
        d, m, y = day.day, day.month, day.year
        ways = [f"{d:02}-{m:02}-{y}", f"{d}-{m}-{y}", f"{y}-{m:02}-{d:02}"]
        for month in (MONTHS[m - 1], MONTHS[m - 1][:3]):
            for number in (f"{d:02}", f"{d}", f"{d}{_ending(d)}"):
                ways += [f"{number} {month} {y}", f"{month} {number} {y}"]
        return [*ways, f"{d:02}-{m:02}-{y % 100:02}", f"{d:02} {MONTHS[m - 1][:3]} {y % 100:02}"]
    if re.fullmatch(r"\d+(\.0+)?", value):
        whole = value.split(".")[0]
        return [whole, f"{whole}.00"]
    return [value]


def parts_of(value: Any) -> list[str]:
    """What to look for on the page: every amount of a table by year, or the value itself."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        rows = [list(v.values()) if isinstance(v, dict) else [v] for v in value]
        found = [part for row in rows for v in row for part in parts_of(v)]
        return list(dict.fromkeys(found))[:MOST_PARTS]
    return [] if value in (None, "", 0) or isinstance(value, bool) else [str(value)]


def _ending(day: int) -> str:
    return "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def _number(words: list[Word], wanted: str) -> list[Box]:
    """The first place with exactly these letters and digits, not as a part of a longer number."""
    target = _letters(wanted)
    if len(target) < MIN_LETTERS:
        return []
    letters = [_letters(word.text) for word in words]
    text = "".join(letters)
    owner = [index for index, word in enumerate(letters) for _ in word]

    def ends(a: int, b: int) -> bool:
        """May the value begin or end between these two letters? "Rs.500" holds 500."""
        outside = a < 0 or b >= len(owner) or owner[a] != owner[b]
        return outside or text[a].isdigit() != text[b].isdigit()

    page, target = text.translate(LOOK_ALIKE), target.translate(LOOK_ALIKE)
    at = page.find(target)
    while at >= 0:
        last = at + len(target) - 1
        run = words[owner[at] : owner[last] + 1]
        if ends(at - 1, at) and ends(last, last + 1) and not (target.isdigit() and _apart(run)):
            return [_around(w.box for w in line) for _, line in groupby(run, key=lambda w: w.line)]
        at = page.find(target, at + 1)
    return []


def _apart(run: list[Word]) -> bool:
    """Are these the numbers of two columns, "15" and "2,860", and not one number 1,52,860?"""
    for a, b in pairwise(run):
        letter = (a.box[2] - a.box[0]) / max(len(a.text), 1)
        if a.line != b.line or b.box[0] - a.box[2] > 1.5 * letter:
            return True
    return False


def _exact(text: str, target: str, owner: list[int]) -> Sequence[int]:
    """The places of the letters of `target` in the page's letters."""
    at = text.find(target)
    while at >= 0:
        end = at + len(target) - 1
        whole = (at == 0 or owner[at] != owner[at - 1]) and (
            end + 1 == len(owner) or owner[end] != owner[end + 1]
        )
        if whole or len(target) >= SHORT:  # "2023" is not the "2023" inside "920231"
            return range(at, end + 1)
        at = text.find(target, at + 1)
    return ()


def _close(text: str, target: str, starts: list[int]) -> Sequence[int]:
    """The matching letters of the run of words most like `target`, if it is like enough."""
    best = SURE_SHORT if len(target) < SHORT else SURE
    same: Sequence[int] = ()
    matcher = SequenceMatcher(None, "", target, autojunk=False)
    for start in starts:
        matcher.set_seq1(text[start : start + len(target)])
        # the first two are quick upper limits of the third
        if min(matcher.real_quick_ratio(), matcher.quick_ratio()) < best:
            continue
        if (ratio := matcher.ratio()) >= best:
            best = ratio
            blocks = [b for b in matcher.get_matching_blocks() if b.size > 1]
            same = [start + b.a + n for b in blocks for n in range(b.size)]
    return same


def find_title(words: list[Word], title: str) -> list[Box]:
    """The heading of a document whose title is a description: "Manufacturer's Authorization
    Form from Signify India" stands under "MANUFACTURER'S AUTHORIZATION FORM". It is the run of
    words on one line that says most of the title in the same order, at least two telling
    words of it. The beginning of a title says what the document is, so it goes first."""
    names = [name for part in re.split(r"[\s,()/\-]+", title) if (name := _letters(part))]
    best = (False, 0, 0.0)
    boxes: list[Box] = []
    for _, row in groupby(words, key=lambda word: word.line):
        line = [(word, text) for word in row if (text := _letters(word.text))]
        for at, first in product(range(len(line)), range(len(names))):
            if line[at][1] in SMALL or not _telling(names[first]):
                continue
            told, last = _same_run([text for _, text in line[at:]], names[first:])
            if len(told) < 2:
                continue
            run = [word.box for word, _ in line[at : at + last + 1]]
            rank = (first == 0, sum(map(len, told)), max(box[3] - box[1] for box in run))
            if rank > best:
                best, boxes = rank, [_around(run)]
    return boxes


def find_facts(words: list[Word], text: str) -> list[Box]:
    """For a sentence that is the AI's own and is not printed on the page: "Tender fee
    Rs. 2,860; EMD Rs. 1,50,000; total Rs. 1,52,860". What it says can still be checked: its
    amounts, numbers and dates, exactly as printed, and its phrases that are on the page."""
    boxes: list[Box] = []
    for number in _numbers(text):
        ways = (_number(words, way) for way in ways_to_write(number))
        boxes += next((found for found in ways if found), [])
    phrases = _phrases(words, text)
    long = [found for told, letters, found in phrases if told > 2 or letters >= CLEARLY_SAID]
    if not boxes and not long and phrases:  # two short words: only if there is nothing better
        long = [max(phrases, key=lambda phrase: phrase[1])[2]]
    return list(dict.fromkeys(boxes + [box for found in long for box in found]))


def _numbers(text: str) -> list[str]:
    """The amounts, numbers and dates in a sentence. A year alone is on every page."""
    numbers: list[str] = []

    def day(match: re.Match[str]) -> str:
        d, month, y = match.groups()
        names = [name[:3].casefold() for name in MONTHS]
        m = int(month) if month.isdigit() else names.index(month[:3].casefold()) + 1
        numbers.append(f"{y}-{m:02}-{int(d):02}")
        return " "

    names = "|".join(name[:3] for name in MONTHS)
    rest = re.sub(
        rf"(?i)\b(\d{{1,2}})[-/. ](\d{{1,2}}|(?:{names})[a-z]*)[-/., ]+(\d{{4}})\b", day, text
    )
    for token in re.findall(r"[A-Za-z0-9][\w/,.\-]*", rest):
        name = token.rstrip(".,/-_")
        if len(re.findall(r"\d", name)) < 4 or re.fullmatch(r"(19|20)\d\d([-/]\d{2,4})?", name):
            continue
        plain = name.replace(",", "")
        numbers.append(plain if re.fullmatch(r"\d+(\.\d+)?", plain) else name)
    return list(dict.fromkeys(numbers))


def _phrases(words: list[Word], text: str) -> list[tuple[int, int, list[Box]]]:
    """The runs of words that a sentence and the page have in common, with how many telling
    words and letters each has. Of the same words in two places, the longer run is meant."""
    page = [(word, name) for word in words if (name := _letters(word.text))]
    names = [name for part in text.split() if (name := _letters(part))]
    found: list[tuple[int, int, list[Box]]] = []
    first = 0
    while first < len(names):
        best: tuple[list[str], int, int] = ([], 0, 0)
        if names[first] not in SMALL:
            for at, (_, name) in enumerate(page):
                if _same_word(name, names[first]):
                    ahead = [n for _, n in page[at : at + 2 * (len(names) - first)]]
                    told, last = _same_run(ahead, names[first:])
                    if len(told) > len(best[0]):
                        best = (told, at, last)
        told, at, last = best
        letters = sum(map(len, told))
        if len(told) < 2 or letters < LEAST_SAID:
            first += 1
            continue
        run = [word for word, _ in page[at : at + last + 1]]
        lines = groupby(run, key=lambda word: word.line)
        boxes = [_around(word.box for word in line) for _, line in lines]
        found.append((len(told), letters, boxes))
        first = names.index(told[-1], first + len(told) - 1) + 1
    return found


def _telling(name: str) -> bool:
    return len(name) > 2 and name not in NOT_TELLING and not name.isdigit()


def _same_run(line: list[str], names: list[str]) -> tuple[list[str], int]:
    """How far a line and a title say the same: the telling words, and the last word's place."""
    told: list[str] = []
    at = name = last = 0
    while at < len(line) and name < len(names):
        if _same_word(line[at], names[name]):
            if _telling(names[name]):
                told.append(names[name])
            if names[name] not in SMALL:
                last = at
            at, name = at + 1, name + 1
        elif line[at] in SMALL:
            at += 1
        elif names[name] in SMALL:
            name += 1
        else:
            break
    return told, last


@lru_cache(maxsize=50_000)
def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 4 or b.isdigit():  # another number is another thing
        return False
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= SURE


# --- a document ---------------------------------------------------------------------------


def ways_to_say(title: str) -> list[str]:
    """A title, the title without what is added in brackets, and the same in the other
    language, "Licence (अनुज्ञप्ती)". Other words in brackets, "(Bajaj Electricals)", do not
    name the document."""
    outside = " ".join(re.sub(r"\([^()]*\)", " ", title).split())
    marathi = bool(DEVANAGARI.search(outside))
    inside = re.findall(r"\(([^()]+)\)", title)
    other = [text for text in inside if bool(DEVANAGARI.search(text)) != marathi]
    return list(dict.fromkeys(way for way in (title, outside, *other) if way))


@dataclass(frozen=True)
class Wanted:
    page: int
    texts: tuple[str, ...]  # the first of these that is found is marked
    is_value: bool = False  # a value itself: looked for in the words found on its page,
    near: str = ""  # or only in the ones with this name
    title: str = ""  # the document's own title: its heading may say only a part of it


PageKey = tuple[int, str]  # a page and what it was read with, "tesseract:eng"
PageWords = dict[PageKey, list[Word]]
Slow = Literal["never", "values", "always"]
_ocr_threads = ThreadPoolExecutor(OCR_AT_ONCE, thread_name_prefix="ocr")


def reader_key(page: int, languages: str, second: bool) -> PageKey:
    return page, f"{'rapidocr' if second else 'tesseract'}:{languages}"


def languages_of(texts: Iterable[str]) -> str:
    return "mar+eng" if any(DEVANAGARI.search(text) for text in texts) else "eng"


def _scanned_words(
    data: bytes, content_type: str, page: int, languages: str, second: bool, saved: PageWords
) -> list[Word]:
    """The words of a scanned page: the saved ones, or read now and added to them."""
    key = reader_key(page, languages, second)
    if key in saved:
        return saved[key]
    words: list[Word] | None = []
    if picture := page_picture(data, content_type, page):
        if not second:
            words = ocr_words(picture, languages)
        elif (lines := read_lines(picture, "mar" in languages)) is None:
            words = None
        else:
            words = [Word(text, box, n) for n, line in enumerate(lines) for text, box in line]
    if words is None:  # the reader failed: not saved, so the next look tries again
        return []
    saved[key] = words
    return words


async def read_scans(
    data: bytes, content_type: str, pages: Iterable[int], languages: str, saved: PageWords
) -> None:
    """Read these pages with Tesseract, if they are scans and not saved yet."""
    loop = asyncio.get_running_loop()

    async def one(page: int) -> None:
        if content_type == "application/pdf":
            own_text: list[Word] = await asyncio.to_thread(text_words, data, page)
            if own_text:
                return
        await loop.run_in_executor(
            _ocr_threads, _scanned_words, data, content_type, page, languages, False, saved
        )

    await asyncio.gather(*(one(page) for page in pages))


def _first_found(words: list[Word], texts: tuple[str, ...]) -> list[Box]:
    return next((boxes for text in texts if (boxes := find_words(words, text))), [])


def _find_all(words: list[Word], wanted: dict[str, Wanted]) -> dict[str, list[Box]]:
    said = {
        name: _first_found(words, item.texts)
        or find_title(words, item.title)
        or (find_facts(words, item.texts[0]) if item.texts and not item.title else [])
        for name, item in wanted.items()
        if not item.is_value
    }
    values = {}
    for name, item in wanted.items():
        if item.is_value:
            near = [item.near] if item.near else list(said)
            inside = [box for n in near for box in said.get(n, [])]
            boxes = (find_value(words, text, inside) for text in item.texts)
            values[name] = next((found for found in boxes if found), [])
    return said | values


def _still_wanted(wanted: dict[str, Wanted], found: dict[str, list[Box]]) -> list[str]:
    """What another reader should look for. Words are not needed once their value is found."""
    done = {item.near for name, item in wanted.items() if item.is_value and found.get(name)}
    return [name for name in wanted if not found.get(name) and name not in done]


async def locate(
    data: bytes,
    content_type: str,
    wanted: dict[str, Wanted],
    saved: PageWords | None = None,
    *,
    slow: Slow = "values",
) -> dict[str, list[Box]]:
    """name -> where its words are on its page ([] if they could not be found).

    `saved`: the words of its scanned pages read before; what is read now is added.
    `slow`: when RapidOCR, which takes many seconds, may read a page. Nobody waits for it only
    to see a title marked ("values"): that is done in the background ("always")."""
    kept: PageWords = {} if saved is None else saved

    async def on_page(page: int, names: list[str]) -> dict[str, list[Box]]:
        here = {name: wanted[name] for name in names}
        found: dict[str, list[Box]] = {}
        if content_type == "application/pdf":
            words = await asyncio.to_thread(text_words, data, page)
            found = _find_all(words, here)
        for second in (False, True):  # Tesseract, then the slower RapidOCR
            if not (left := _still_wanted(here, found)):
                break
            languages = languages_of(text for item in here.values() for text in item.texts)
            if second and reader_key(page, languages, second) not in kept:
                only_title = all(here[name].title for name in left)
                if slow == "never" or (slow == "values" and only_title):
                    break
            words = await asyncio.get_running_loop().run_in_executor(
                _ocr_threads, _scanned_words, data, content_type, page, languages, second, kept
            )
            read = _find_all(words, here)
            found |= {name: read[name] for name in left}
        return {name: found.get(name, []) for name in names}

    pages: dict[int, list[str]] = {}
    for name, item in wanted.items():
        pages.setdefault(item.page, []).append(name)
    results = await asyncio.gather(*(on_page(page, names) for page, names in pages.items()))
    return {name: boxes for result in results for name, boxes in result.items()}
