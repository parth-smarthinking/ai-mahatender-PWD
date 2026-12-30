"""How a DTP format looks: fonts, sizes, spacing and tables, measured in the published PDFs.

It stands in format_<X>.yaml under `look`, apart from the text, which is in the `clauses` table.
A section's look is the default one with what the section, and then a single clause by its title,
says differently. All lengths are in points; positions count from the left margin.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TableLook(_Part):
    kind: Literal["grid", "plain", "open"] = "grid"  # all lines, none, or only above and below
    left: float = 0
    widths: list[float] = Field(default_factory=list)  # of each column; empty: by its text
    heights: list[float] = Field(default_factory=list)  # least height of each row; 0: by its text
    size: float | None = None
    line: float | None = None
    font: str = ""
    small: float | None = None  # size of ^^small^^ text
    aligns: str = ""  # one letter for each column: l, c, r or j
    head: int = 0  # so many first rows are its heading: in the middle, on every page
    fill: str = ""  # colour behind the heading, as BFBFBF
    middle: bool = False  # text halfway down the cell
    pad: float = 5.4  # Word's own space at both sides of a cell
    after: float = 0  # space below the table


class HeadLook(_Part):
    size: float | None = None
    font: str = ""
    bold: bool | None = None  # a heading is bold, a line in the middle is not
    underline: bool = False
    line: float | None = None
    after: float | None = None
    left: float = 0  # moves the middle to the right
    rule: str = ""  # colour of a thin line below


class Look(_Part):
    font: str = ""
    size: float | None = None
    small: float | None = None  # size of ^^small^^ text
    bold: bool = False  # all of its paragraphs
    line: float | None = None  # at least so much from one line to the next
    after: float | None = None  # below a paragraph
    heading: HeadLook = HeadLook()
    centre: HeadLook = HeadLook()
    right: float = 0  # lines "to the right" are in the middle of the page from here on
    indent: float = 24  # the text of a list line, from its number
    hanging: bool = True  # false: only the first line starts after the number
    nested: float = 0  # "(i)" and "(A)" lines stand this far under "1.4" lines
    bold_numbers: bool = False
    under: bool = False  # paragraphs after a list line stand under its text
    first_line: float = 0
    underline_headings: bool = False  # a paragraph that is bold as a whole
    tables: list[TableLook] = Field(default_factory=list)  # the first, second, ... of a clause
    emblem: float = 0  # height of the State Emblem above the clause
    wide: bool = False  # on a page turned to landscape
    # The clause as one table: a note beside its text, numbered rows, a form turned upwards, or
    # the index with its title and note
    shape: Literal["", "notes", "numbered", "turned", "index"] = ""
    stamp: str = ""  # printed over a turned form, in a rounded frame


class Looks(_Part):
    """Empty for a format that has no measured look yet: it is printed plainly."""

    default: Look = Look()
    sections: dict[str, Look] = Field(default_factory=dict)
    clauses: dict[str, Look] = Field(default_factory=dict)  # by the clause's title
    # Sections with their own header, in the order of the style file's parts; its last part is
    # for all the others
    front: list[str] = Field(default_factory=list)
    emblem: str = ""  # picture in the division's folder

    def __bool__(self) -> bool:
        return bool(self.sections)

    def of(self, section: str, title: str = "") -> Look:
        said: dict[str, Any] = {}
        for look in (self.default, self.sections.get(section), self.clauses.get(title)):
            if look:
                said |= {name: getattr(look, name) for name in look.model_fields_set}
        return Look(**said)
