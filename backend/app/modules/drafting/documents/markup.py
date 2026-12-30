"""The small markup of a clause's text, and filling in its {blanks}.

    A blank line starts a new paragraph; a single line break stays a line break.
    **bold**
    # Heading, in the middle of the line        > a centred line        >> a line to the right
    1. or 1) or a) or (i) or - at the start of a line: a list line, indented under its number
    | cell | cell |                             a table row; " // " in a cell starts a new line
    ===                                         a new page
    {name}                                      a value
    {schedule_b} {requirements_table} {index_table}, alone on a line: a table code draws

Everything else is printed as it is: there is no HTML and no other formatting.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Literal

TABLES = ("schedule_b", "requirements_table", "index_table")
PAGES = "dtp_pages"  # how many pages the finished DTP has
PAGE_OF = "page_"  # page_<section>: the page that section starts on

_BLANK = re.compile(r"\{([a-z][a-z0-9_]*)\}")
# A value with what is read as part of it: "Rs. {emd}/-", "{validity_days} days"
_VALUE = re.compile(r"((?:Rs\.?\s*)?\{[a-z][a-z0-9_]*\}(?:\s*/-)?(?:\s+[Dd]ays?\b)?)")
# "1." "1.25" "2)" "(a)" "iv)" "-", but not a line that starts with a plain number ("60 days")
_LIST = re.compile(
    r"^(\d{1,3}(?:\.\d{1,3}){1,3}[.)]?|\(?\d{1,3}[.)]|\(?[a-zA-Z][.)]|\(?[ivx]{1,5}[.)]|[-•])\s+"
)

Kind = Literal["paragraph", "heading", "centre", "right", "list", "table", "page", "drawn"]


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


@dataclass
class Block:
    kind: Kind
    runs: list[Run] = field(default_factory=list)
    marker: str = ""  # of a list line: "1.", "(a)", "-"
    rows: list[list[list[Run]]] = field(default_factory=list)  # of a table: rows, cells, runs
    name: str = ""  # of a drawn table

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
    if text.count("**") % 2:
        out.append("a ** without its partner")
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
    pieces = [(piece, i % 2 == 1) for i, piece in enumerate(text.split("**")) if piece]
    out = []
    for piece, bold in pieces:
        for i, part in enumerate(_VALUE.split(piece)):
            if part:
                name = blanks(part)[0] if i % 2 else ""
                out.append(Run(fill(part, tokens), bold, name))
    return out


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
            rows.append([_runs(re.sub(r"\s+//\s+", "\n", c.strip()), tokens) for c in cells])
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
