"""Proof that the finished documents are right, read back from the files themselves.

Every result has the shape {document, check, ok, detail, level, page, line}. A failed "error"
stops the version from becoming a tender; a "warning" only needs a look, so it stays ok.
"""

import io
import itertools
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from docx import Document
from docx.oxml.ns import qn

from app.modules.drafting.documents.assemble import Printed, values_used
from app.modules.drafting.documents.division import list_work_types
from app.modules.drafting.documents.markup import Block, blanks, parse
from app.modules.drafting.documents.pdf_export import Layout
from app.modules.drafting.documents.template import Setup

MOST = 20  # findings listed for one check
_MARATHI = re.compile(r"[\u0900-\u097f]")
# Must read the same in every document that prints it, e.g. {emd} here and {emd_words} there
SHARED = ("name_of_work", "estimate_no", "estimated_cost", "emd", "security_deposit",
          "bid_start", "bid_end", "opening")  # fmt: skip


def result(
    document: str, check: str, ok: bool, detail: str | None = None, *,
    level: str = "error", page: int | None = None, line: int | None = None,
) -> dict[str, Any]:  # fmt: skip
    return {"document": document, "check": check, "ok": ok, "detail": detail, "level": level,
            "page": page, "line": line}  # fmt: skip


def squash(text: str) -> str:
    """Without spaces and line breaks: a PDF breaks lines wherever they are full. A hyphen at
    the end of a line is read back by pdfium as a mark of its own."""
    text = text.replace("\ufffe", "-").replace("\x02", "-")
    return re.sub(r"[\s\u00ad\u200b]+", "", unicodedata.normalize("NFKC", text))


@dataclass(frozen=True)
class Read:
    """A finished document as it was read back."""

    name: str  # dtp | notice
    pages: list[str]
    bare: list[str]  # squash of each page, without its number, header and footer
    # Squash of the Word file. Marathi is looked for there: its letters come out of a PDF in the
    # order they are drawn, not as they are typed.
    word: str

    @property
    def flat(self) -> str:
        return "".join(self.bare)

    def has(self, text: str) -> bool:
        wanted = squash(text)
        if _MARATHI.search(text):
            return wanted in self.word
        return wanted in self.flat or self._over_two_pages(wanted)

    def _over_two_pages(self, wanted: str) -> bool:
        """Whether it starts on one page and ends on the next. In a table row that is split,
        the other cells and the repeated heading stand between the halves. Nothing may be
        missing: both halves together are the whole text."""
        for page, following in itertools.pairwise(self.bare):
            low, high = 0, len(wanted)  # the longest beginning that is on this page
            while low < high:
                middle = (low + high + 1) // 2
                low, high = (middle, high) if wanted[:middle] in page else (low, middle - 1)
            if low >= 12 and any(wanted[n:] in following for n in range(low, low // 2, -1)):
                return True
        return False

    @classmethod
    def of(cls, name: str, pages: list[str], setup: Setup, docx: bytes = b"") -> "Read":
        repeated = [squash(t) for t in (setup.format.header, setup.format.footer) if t]
        bare = []
        for number, page in enumerate(pages, start=1):
            text = squash(page)
            for piece in repeated:
                # Header and footer are read first, each once; the page number stands before the
                # header. A number after them is the text's own: "18." may start page 18.
                own = f"{number}{piece}"
                text = text.replace(own if own in text else piece, "", 1)
            bare.append(text)
        return cls(name, pages, bare, squash(word_text(docx)) if docx else "")

    def page_of(self, text: str) -> int | None:
        wanted = squash(text)
        return next((n for n, p in enumerate(self.pages, 1) if wanted in squash(p)), None)


def word_text(docx: bytes) -> str:
    """All the text of a Word file's body, in order."""
    body = Document(io.BytesIO(docx)).element.body
    return "".join(t.text or "" for t in body.iter(qn("w:t")))


def which_document(docx: bytes, clauses: list[Printed], tokens: dict[str, str]) -> str:
    """Whether an edited Word file is the DTP or the notice: only the DTP has other clauses
    than the notice's."""
    text = squash(word_text(docx))
    others = [c for c in clauses if c.section != "notice" and c.locked]
    found = sum(any(squash(p) in text for p in _pieces(c, tokens) if len(p) > 40) for c in others)
    return "dtp" if found * 5 > len(others) else "notice"


def _pieces(clause: Printed, tokens: dict[str, str]) -> list[str]:
    """What must be found in the document: each paragraph, and each cell of a table by itself."""
    out: list[str] = []
    for block in parse(clause.text, tokens):
        if block.kind == "table":
            out += ["".join(r.text for r in cell) for row in block.rows for cell in row]
        elif block.kind not in ("page", "drawn"):
            out.append(Block("list", block.runs, block.marker).text)
    return [p for p in out if squash(p)]


def _missing(read: Read, clauses: Iterable[Printed], tokens: dict[str, str]) -> list[str]:
    return [
        f'{c.title}: "{" ".join(piece.split())[:120]}"'
        for c in clauses
        for piece in _pieces(c, tokens)
        if not read.has(piece)
    ]


def _listed(found: list[str]) -> str:
    more = f" (and {len(found) - 5} more)" if len(found) > 5 else ""
    return "; ".join(found[:5]) + more


def text_checks(
    read: Read, clauses: list[Printed], tokens: dict[str, str], drawn: list[str]
) -> list[dict[str, Any]]:
    """Every value is where its blank was, and the legal text is word for word the standard."""
    filled = [c for c in clauses if blanks(c.text)]
    missing = _missing(read, filled, tokens)
    missing += [f'"{t[:120]}"' for t in drawn if squash(t) and not read.has(t)]
    changed = _missing(read, [c for c in clauses if c.locked], tokens)
    return [
        result(read.name, "values_present", not missing,
               f"Not found in the document: {_listed(missing)}" if missing else None),
        result(read.name, "locked_intact", not changed,
               f"Standard text was changed: {_listed(changed)}" if changed else None),
    ]  # fmt: skip


# --- words that belong to another tender ----------------------------------------------------


def _pattern(phrase: str) -> re.Pattern[str]:
    words = r"\s+".join(re.escape(w) for w in phrase.split())
    return re.compile(rf"(?<!\w){words}(?:s|es)?(?!\w)", re.IGNORECASE)


def _find(
    read: Read, phrases: Iterable[str], ignore: Iterable[str]
) -> list[tuple[str, int, int, str]]:
    """(phrase, page, line, the line's text) of every place one of the phrases is printed."""
    out = []
    ignored = [_pattern(p) for p in ignore]
    searched = [(p, _pattern(p)) for p in phrases]
    for number, original in enumerate(read.pages, start=1):
        page = original.replace("\r\n", "\n").replace("\r", "\n")
        text = page
        for pattern in ignored:  # blanked out, so the places of everything else stay the same
            text = pattern.sub(lambda m: re.sub(r"\S", " ", m[0]), text)
        for phrase, pattern in searched:
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start())
                out.append((phrase, number, line + 1, page.split("\n")[line].strip()))
    return out


def _own_text(values: dict[str, Any], setup: Setup) -> str:
    """Everything the officer entered, and the office's own details: always allowed."""

    def words(value: Any) -> Iterable[str]:
        if isinstance(value, dict):
            for v in value.values():
                yield from words(v)
        elif isinstance(value, list):
            for v in value:
                yield from words(v)
        elif value is not None:
            yield str(value)

    office = setup.office
    return " \n ".join(
        [*words(values), office.name, office.signature, office.site_area, setup.division.title]
    )


def foreign_words(read: Read, values: dict[str, Any], setup: Setup) -> list[dict[str, Any]]:
    """Places of older tenders, and words of kinds of work this tender does not have."""
    own = _own_text(values, setup)
    places = [p for p in setup.division.place_names if not _pattern(p).search(own)]
    picked = {w.key for w in setup.work_types}
    allowed = {word.lower() for w in setup.work_types for word in w.words}
    other = {
        word: w.title
        for w in list_work_types(setup.division.id)
        if w.key not in picked
        for word in w.words
        if word.lower() not in allowed and not _pattern(word).search(own)
    }
    out = []
    for check, found in (
        ("no_old_place", [(p, n, x, t, f'"{p}" is not a place of this tender')
                          for p, n, x, t in _find(read, places, [])]),
        ("no_wrong_work", [(p, n, x, t, f'"{p}" belongs to {other[p]} work, which was not picked')
                           for p, n, x, t in _find(read, other, setup.format.allowed_phrases)]),
    ):  # fmt: skip
        out += [
            result(read.name, check, False, f"{why}: {text[:160]}", page=page, line=line)
            for _, page, line, text, why in found[:MOST]
        ] or [result(read.name, check, True)]
    return out


# --- the documents together -----------------------------------------------------------------


def consistent(
    documents: list[tuple[Read, list[Printed]]], tokens: dict[str, str]
) -> list[dict[str, Any]]:
    """The facts of the tender are printed, in the same words, in both documents."""
    out = []
    for name in SHARED:
        forms = [n for n in tokens if n == name or n.startswith(f"{name}_")]
        lacking = []
        for read, clauses in documents:
            used = [n for n in values_used(clauses) if n in forms or _holds(n, name)]
            if not used or any(squash(tokens[n]) not in read.flat for n in used):
                lacking.append(read.name)
        out.append(
            result("all", f"{name}_consistent", not lacking,
                   f"Missing or different in: {', '.join(lacking)}" if lacking else None)
        )  # fmt: skip
    return out


def _holds(used: str, name: str) -> bool:
    return used == "work_title" and name in ("name_of_work", "estimate_no")


def page_check(read: Read) -> dict[str, Any]:
    """No page without anything on it but its header and footer."""
    empty = [n for n, text in enumerate(read.bare, start=1) if not text]
    listed = ", ".join(map(str, empty[:10]))
    return result(read.name, "no_empty_page", not empty,
                  f"Nothing is printed on page {listed}" if empty else None,
                  page=empty[0] if empty else None)  # fmt: skip


def index_check(planned: Layout, read: Read, clauses: list[Printed], tokens: dict[str, str]
                ) -> dict[str, Any]:  # fmt: skip
    """The page numbers in the index are the pages the sections really start on."""
    wrong = []
    if len(read.pages) != planned.pages:
        wrong.append(f"{len(read.pages)} pages instead of {planned.pages}")
    for section, start in planned.starts.items():
        first = next((c for c in clauses if c.section == section), None)
        pieces = [p for p in _pieces(first, tokens) if not _MARATHI.search(p)] if first else []
        # the beginning is enough: the paragraph may go on on the next page
        if pieces and squash(pieces[0])[:40] not in squash("".join(read.pages[start - 1 : start])):
            wrong.append(f"{section} does not start on page {start}")
    return result(read.name, "index_matches_pages", not wrong, "; ".join(wrong) or None)


def boq_check(
    cells: list[dict[str, Any]], read: dict[tuple[int, int], Any], stamp: Any, macros: bool,
    schedule_total: int,
) -> list[dict[str, Any]]:  # fmt: skip
    """The workbook still is NIC's, and asks for exactly the amount of Schedule B."""
    wrong = []
    for cell in cells:
        got = read[tuple(cell["cell"])]
        same = (
            Decimal(str(got)) == Decimal(cell["text"])
            if isinstance(got, float)
            else str(got).rstrip() == cell["text"]
        )
        if not same:
            wrong.append(f"cell {cell['cell']} reads back differently")
    amounts = [read[tuple(c["cell"])] for c in cells if c["field"] == "estimated_cost"]
    if [Decimal(str(a)) for a in amounts] != [Decimal(schedule_total)]:
        wrong.append(f"its amount is not the Schedule B total, Rs. {schedule_total}")
    intact = read[(1, 0)] == stamp and macros
    return [
        result("boq", "boq_matches_schedule_b", not wrong, "; ".join(wrong) or None),
        result("boq", "boq_format_intact", intact,
               None if intact else "BOQ version stamp or macros changed"),
    ]  # fmt: skip
