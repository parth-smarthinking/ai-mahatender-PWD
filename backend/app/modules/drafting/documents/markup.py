"""The small markup of a clause's text, and filling in its {blanks}.

    A blank line starts a new paragraph; a single line break stays a line break.
    **bold**  ++underlined++  ~~italic~~  !!red!!  ^^small^^
    # Heading, in the middle of the line        > a centred line        >> a line to the right
    1. or 1) or a) or (i) or - at the start of a line: a list line, indented under its number
    | cell | cell |                             a table row; " // " in a cell starts a new line
                                                a cell with only < belongs to the one before it,
                                                with only ^ to the one above it
    ===                                         a new page
    ---                                         a line across the page
    @24                                         24 points of empty space
    {name}                                      a value
    {schedule_b} {requirements_table} {index_table}, alone on a line: a table code draws

Everything else is printed as it is: there is no HTML and no other formatting.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Literal

TABLES = ("schedule_b", "requirements_table", "index_table")
PAGES = "dtp_pages"  # how many pages the finished DTP has
PAGE_OF = "page_"  # page_<section>: the page that section starts on

_SPACE = re.compile(r"@(\d{1,3})")
_BLANK = re.compile(r"\{([a-z][a-z0-9_]*)\}")
# A value with what is read as part of it: "Rs. {emd}/-", "{validity_days} days"
_VALUE = re.compile(r"((?:Rs\.?\s*)?\{[a-z][a-z0-9_]*\}(?:\s*/-)?(?:\s+[Dd]ays?\b)?)")
# "1." "1.25" "2)" "(a)" "iv)" "-", but not a line that starts with a plain number ("60 days")
_LIST = re.compile(
    r"^(\d{1,3}(?:\.\d{1,3}){1,3}[.)]?|\(?\d{1,3}[.)]|\(?[a-zA-Z][.)]|\(?[ivx]{1,5}[.)]|[-•])\s+"
)

Kind = Literal["paragraph", "heading", "centre", "right", "list", "table", "page", "drawn",
               "rule", "space"]  # fmt: skip
UNPRINTED = ("page", "drawn", "rule", "space")  # blocks without a text of their own
_MARKS = {"**": "bold", "++": "underline", "~~": "italic", "!!": "red", "^^": "small"}
_MARK = re.compile(r"(\*\*|\+\+|~~|!!|\^\^)")


class BlankError(ValueError):
    """A blank without a value: the document can't be made."""

    def __init__(self, name: str) -> None:
        super().__init__(f"There is no value for {{{name}}}")
        self.name = name


@dataclass(frozen=True)
class Run:
    text: str
    bold: bool = False
    value: str = ""  # the blank it was filled into, or the field a drawn table took it from
    underline: bool = False
    italic: bool = False
    red: bool = False
    small: bool = False
    page: str = ""  # a page number: PAGES, or the section whose first page it is


class Merged(list[Run]):
    """A table's cell that belongs to the one on its left ("<") or above it ("^")."""

    def __init__(self, into: str) -> None:
        super().__init__()
        self.into = into


@dataclass
class Block:
    kind: Kind
    runs: list[Run] = field(default_factory=list)
    marker: str = ""  # of a list line: "1.", "(a)", "-"
    rows: list[list[list[Run]]] = field(default_factory=list)  # of a table: rows, cells, runs
    name: str = ""  # of a drawn table
    points: float = 0  # of an empty space

    @property
    def text(self) -> str:
        """As it is printed, for comparing with a finished document."""
        parts = [self.marker] if self.marker else []
        parts.append("".join(r.text for r in self.runs))
        parts += ["".join(r.text for r in cell) for row in self.rows for cell in row]
        return " ".join(parts)


def blanks(text: str) -> list[str]:
    return _BLANK.findall(text)


def problems(text: str) -> list[str]:
    """Markup that would be printed as rubbish."""
    out = []
    if re.search(r"[{}]", _BLANK.sub("", text)):
        out.append("a { or } that is not part of a {blank}")
    for sign in _MARKS:
        if text.count(sign) % 2:
            out.append(f"a {sign} without its partner")
    lines = [line.strip() for line in text.splitlines()]
    for name in TABLES:
        if f"{{{name}}}" in text and lines.count(f"{{{name}}}") != text.count(f"{{{name}}}"):
            out.append(f"{{{name}}} must be alone on its line")
    return out


def fill(text: str, tokens: Mapping[str, str]) -> str:
    """The text with its values. A blank without a value is an error, never an empty space."""

    def value(match: re.Match[str]) -> str:
        name = match[1]
        if name in TABLES:
            return match[0]
        if name not in tokens:
            raise BlankError(name)
        given = tokens[name]
        lead = " " if given[:1] == " " else ""  # " (2nd Call)" follows the name of work
        return lead + " ".join(given.split())

    return _BLANK.sub(value, text)


def _runs(text: str, tokens: Mapping[str, str]) -> list[Run]:
    """The markup is read before the values go in, so a value can't be taken for markup."""
    out: list[Run] = []
    on: dict[str, Any] = dict.fromkeys(_MARKS.values(), False)
    for piece in _MARK.split(text):
        if piece in _MARKS:
            on[_MARKS[piece]] = not on[_MARKS[piece]]
        elif piece:
            for part, page in _by_page(piece):
                pieces = [(part, "")] if page else _by_value(part)
                for text_of, name in pieces:
                    run = Run(fill(text_of, tokens), value=name, page=page)
                    out.append(replace(run, **on))
    return out


def _by_value(text: str) -> Iterator[tuple[str, str]]:
    """The text in pieces, each value by itself with the name of its blank."""
    for i, part in enumerate(_VALUE.split(text)):
        if part:
            yield part, blanks(part)[0] if i % 2 else ""


def _by_page(text: str) -> Iterator[tuple[str, str]]:
    """The text in pieces, each page number by itself: Word keeps those up to date."""
    start = 0
    for match in _BLANK.finditer(text):
        name = match[1]
        if name == PAGES or name.startswith(PAGE_OF):
            if match.start() > start:
                yield text[start : match.start()], ""
            yield match[0], name if name == PAGES else name.removeprefix(PAGE_OF)
            start = match.end()
    if start < len(text):
        yield text[start:], ""


def _cell(text: str, tokens: Mapping[str, str]) -> list[Run]:
    if text in ("<", "^"):
        return Merged(text)
    # " // // " leaves an empty line between
    breaks = re.sub(r"(?:\s+//(?=\s|$))+ ?", lambda m: "\n" * m[0].count("//"), text)
    return _runs(breaks, tokens)


def parse(text: str, tokens: Mapping[str, str]) -> Iterator[Block]:
    """The blocks of a clause, with its values filled in."""
    waiting: list[str] = []  # lines of the paragraph being read
    rows: list[list[list[Run]]] = []

    def flush() -> Iterator[Block]:
        if waiting:
            yield Block("paragraph", _runs("\n".join(waiting), tokens))
            waiting.clear()
        if rows:
            yield Block("table", rows=list(rows))
            rows.clear()

    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if line.startswith("|"):
            if waiting:
                yield from flush()
            cells = line.strip("|").split("|")
            rows.append([_cell(c.strip(), tokens) for c in cells])
            continue
        if rows:
            yield from flush()
        if not line:
            yield from flush()
            continue
        drawn = _BLANK.fullmatch(line)
        listed = _LIST.match(line)
        if line == "===":
            yield from flush()
            yield Block("page")
        elif line == "---":
            yield from flush()
            yield Block("rule")
        elif space := _SPACE.fullmatch(line):
            yield from flush()
            yield Block("space", points=float(space[1]))
        elif drawn and drawn[1] in TABLES:
            yield from flush()
            yield Block("drawn", name=drawn[1])
        elif line.startswith("# "):
            yield from flush()
            yield Block("heading", _runs(line[2:], tokens))
        elif line.startswith(">> "):
            yield from flush()
            yield Block("right", _runs(line[3:], tokens))
        elif line.startswith("> "):
            yield from flush()
            yield Block("centre", _runs(line[2:], tokens))
        elif listed:
            yield from flush()
            yield Block("list", _runs(line[listed.end() :], tokens), marker=listed[1])
        else:
            waiting.append(line)
    yield from flush()
