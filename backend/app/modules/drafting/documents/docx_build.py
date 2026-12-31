"""Build the DTP or the notice as a Word document from its clauses.

The page size, fonts, header and footer come from the format's own .docx file, which anyone can
change in Word. The clauses' markup (markup.py) becomes ordinary Word paragraphs and tables, so
the officer can edit the result. Three tables are drawn here, from the values: Schedule B, the
papers bidders must submit, and the index.
"""

import copy
import io
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu, Pt, RGBColor
from docx.text.paragraph import Paragraph

from app.criteria.doc_types import load_document_types
from app.modules.drafting.documents import docx_parts as parts
from app.modules.drafting.documents.assemble import Printed
from app.modules.drafting.documents.items import (
    Item,
    figure,
    grand_total,
    rate_words,
    rounded,
    total,
    total_words,
)
from app.modules.drafting.documents.markup import PAGES, Block, Run, parse
from app.modules.drafting.documents.pdf_export import Layout, mark
from app.modules.drafting.documents.template import Setup
from app.modules.drafting.documents.values import class_wanted

LEFT, CENTRE, RIGHT, JUSTIFY = (
    WD_ALIGN_PARAGRAPH.LEFT,
    WD_ALIGN_PARAGRAPH.CENTER,
    WD_ALIGN_PARAGRAPH.RIGHT,
    WD_ALIGN_PARAGRAPH.JUSTIFY,
)
SMALL = Pt(9)
INDENT = Pt(24)

_WATERMARK = """
<w:r {ns}><w:rPr><w:noProof/></w:rPr><w:pict>
 <v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800"
   path="m@7,l@8,m@5,21600l@6,21600e"><v:formulas>
   <v:f eqn="sum #0 0 10800"/><v:f eqn="prod #0 2 1"/><v:f eqn="sum 21600 0 @1"/>
   <v:f eqn="sum 0 0 @2"/><v:f eqn="sum 21600 0 @3"/><v:f eqn="if @0 @3 0"/>
   <v:f eqn="if @0 21600 @1"/><v:f eqn="if @0 0 @2"/><v:f eqn="if @0 @4 21600"/>
   </v:formulas><v:path textpathok="t" o:connecttype="rect"/><v:textpath on="t" fitshape="t"/>
 </v:shapetype>
 <v:shape id="DraftWatermark" o:spid="_x0000_s2049" type="#_x0000_t136" stroked="f"
   fillcolor="#bfbfbf" style="position:absolute;margin-left:0;margin-top:0;width:480pt;
   height:60pt;rotation:315;z-index:-251658752;mso-position-horizontal:center;
   mso-position-horizontal-relative:margin;mso-position-vertical:center;
   mso-position-vertical-relative:margin">
   <v:fill opacity=".5"/><v:textpath style="font-family:Arial;font-size:1pt" string="{text}"/>
 </v:shape></w:pict></w:r>"""
_NS = (
    nsdecls("w")
    + ' xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"'
)


@dataclass
class Content:
    """What the drawn tables show."""

    setup: Setup
    works: dict[str, list[Item]]
    requirements: list[dict[str, Any]]
    tokens: dict[str, str]
    layout: Layout | None = None  # None while the pages are not known yet
    printed: list[str] = field(default_factory=list)  # text of the drawn tables, for the checks
    important: frozenset[str] = frozenset()  # blanks printed in bold: amounts, dates, periods
    entered: frozenset[str] = frozenset()  # blanks filled from the form
    highlight: bool = False  # mark what comes from the form in yellow (drafts only)


class _Writer:
    def __init__(self, style: Path, content: Content, marked: bool) -> None:
        self.doc = docx.Document(str(style))
        body = self.doc.element.body
        # A style file may have more parts: the last one's header and footer are the usual ones
        self.front_pages = body.findall(f".//{qn('w:pPr')}/{qn('w:sectPr')}")
        for old in list(body):  # the style file's own sample text
            if old.tag != qn("w:sectPr"):
                body.remove(old)
        self.content, self.marked = content, marked
        self.new_page = False
        self.last: Any = None  # the paragraph written last
        self.key = self.waiting = ""  # the section; and the one whose start is not marked yet
        self.bookmarks = 0
        page: Any = self.doc.sections[0]
        self.width = int(page.page_width - page.left_margin - page.right_margin)

    # --- paragraphs ---------------------------------------------------------------------

    def paragraph(self, runs: list[Run], align: Any = JUSTIFY, size: Any = None) -> Any:
        below_table = self._after_table()
        p = self.doc.add_paragraph()
        self._written(p)
        p.alignment = align
        if self.new_page:
            p.paragraph_format.page_break_before = True
            self.new_page = False
        elif below_table:
            p.paragraph_format.space_before = Pt(8)
        above = p._p.getprevious()
        if align == RIGHT and above is not None and above.tag == qn("w:p"):
            # The lines of a signature stay together, with the last line above them
            Paragraph(above, p._parent).paragraph_format.keep_with_next = True
        elif _is_heading(runs):
            p.paragraph_format.keep_with_next = True  # a heading is never last on a page
        self.write(p, runs, size)
        return p

    def write(self, paragraph: Any, runs: list[Run], size: Any) -> None:
        for run in runs:
            for made in add_run(paragraph, run):
                made.bold = self.is_bold(run) or None
                self.mark_entered(made, run)
                if size is not None:
                    made.font.size = size

    def is_bold(self, run: Run) -> bool:
        return run.bold or run.value in self.content.important

    def mark_entered(self, made: Any, run: Run) -> None:
        """In a draft, what comes from the form is yellow."""
        if self.content.highlight and run.value in self.content.entered:
            made.font.highlight_color = WD_COLOR_INDEX.YELLOW

    def _after_table(self) -> bool:
        last = self.doc.element.body[-1]  # the page settings always stand last
        before = last.getprevious() if last.tag == qn("w:sectPr") else last
        return before is not None and before.tag == qn("w:tbl")

    def _spacer(self) -> None:
        """A line of almost no height: Word needs one between two tables and after the last."""
        p = self.doc.add_paragraph()
        p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.line_spacing = Pt(6)

    # Bookmarks at the start and end of each section, for the page numbers in the index: they are
    # fields, so they follow when an officer changes the document.

    def _written(self, paragraph: Any) -> None:
        self.last = paragraph
        if self.waiting:
            self._bookmark(paragraph, start_of(self.waiting))
            self.waiting = ""

    def _bookmark(self, paragraph: Any, name: str) -> None:
        self.bookmarks += 1
        parts.bookmark(paragraph, name, self.bookmarks)

    def _helper_line(self, size: Any = None) -> Any:
        """An empty line before a table. The section starts in the table: Word editors move
        such a line to the page before."""
        waiting, self.waiting = self.waiting, ""
        p = self.paragraph([], LEFT, size)
        self.waiting = waiting
        return p

    def _next_section(self, key: str) -> None:
        self._close_section()
        self.key = self.waiting = key

    def _close_section(self) -> None:
        if self.key and self.last is not None:
            self._bookmark(self.last, end_of(self.key))

    def section(self, key: str) -> None:
        """Marks where a section starts; in the copy whose pages are counted also in its text."""
        self._next_section(key)
        if self.marked:
            p = self.paragraph([], LEFT)
            run = p.add_run(mark(key))
            run.font.size, run.font.color.rgb = Pt(1), RGBColor(255, 255, 255)
            p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.line_spacing = Pt(1)
            p.paragraph_format.keep_with_next = True

    def clause(self, title: str, blocks: list[Block]) -> None:
        for block in blocks:
            self.block(copy.copy(block))

    def block(self, block: Block) -> None:
        if block.kind in ("rule", "space"):
            return  # only for a format with a look of its own
        if block.kind == "page":
            self.new_page = True
        elif block.kind == "drawn":
            getattr(self, block.name)()
        elif block.kind == "table":
            self.table(block.rows)
        elif block.kind == "heading":
            p = self.paragraph([replace(r, bold=True) for r in block.runs], CENTRE, Pt(13))
            p.paragraph_format.keep_with_next = True
        elif block.kind == "list":
            p = self.paragraph([Run(f"{block.marker}\t"), *block.runs])
            p.paragraph_format.keep_with_next = _is_heading(block.runs)
            p.paragraph_format.left_indent = INDENT
            p.paragraph_format.first_line_indent = -INDENT
            p.paragraph_format.tab_stops.add_tab_stop(INDENT)
        else:
            align = {"centre": CENTRE, "right": RIGHT}.get(block.kind, JUSTIFY)
            # A justified line that ends in a line break would be stretched over the page.
            if align is JUSTIFY and any("\n" in r.text for r in block.runs):
                align = LEFT
            self.paragraph(block.runs, align)

    # --- tables -------------------------------------------------------------------------

    def table(
        self, rows: list[list[list[Run]]], widths: Sequence[float] | None = None,
        aligns: list[Any] | None = None, header: int = 0, size: Any = None,
    ) -> Any:  # fmt: skip
        """widths: shares of the page's width; without them they follow the text's length."""
        columns = max(len(r) for r in rows)
        if self.new_page:  # a table can't start a page by itself
            self._helper_line(Pt(2))
        elif self._after_table():
            self._spacer()
        made = self.doc.add_table(rows=0, cols=columns)
        made.style, made.alignment, made.autofit = "Table Grid", WD_TABLE_ALIGNMENT.CENTER, False
        shares = widths or _shares(rows, columns)
        if widths is None and size is None and sum(shares) > LINE:
            size = SMALL  # many narrow columns
        sizes = [Emu(int(self.width * s / sum(shares))) for s in shares]
        for column, size_of in zip(made.columns, sizes, strict=True):
            column.width = size_of  # LibreOffice goes by the columns, Word by the cells
        for number, cells in enumerate(rows):
            row = made.add_row()
            if _lines(cells, shares) <= MOST_LINES:
                row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            if number < header:
                _repeat(row)
            for i in range(columns):
                cell, runs = row.cells[i], cells[i] if i < len(cells) else []
                cell.width = sizes[i]
                p = cell.paragraphs[0]
                self._written(p)
                p.alignment = CENTRE if number < header else (aligns[i] if aligns else LEFT)
                p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.keep_with_next = number == 0  # never the heading row alone
                self.write(p, runs, size)
                self.content.printed.append("".join(r.text for r in runs))
        return made

    def index_table(self) -> None:
        layout, head = self.content.layout, ["Sr. No.", "Description", "From page", "To page"]
        rows = [[_bold(h)] for h in head]
        ends = layout.ends() if layout else {}
        lines = [rows]
        shown = [s for s in self.content.setup.format.sections if s.in_index]
        if layout:
            shown = [s for s in shown if s.key in layout.starts]
        for number, section in enumerate(shown, start=1):
            first = str(layout.starts[section.key]) if layout else "000"
            last = str(ends[section.key]) if layout else "000"
            pages = [Run(first, page=section.key), Run(last, page=f"{END}{section.key}")]
            lines.append([[Run(str(number))], [Run(section.title)], *([p] for p in pages)])
        self.table(lines, [10, 66, 12, 12], [CENTRE, LEFT, CENTRE, CENTRE], header=1)

    def requirements_table(self) -> None:
        lines = [[[_run] for _run in map(_bold, ("Sr. No.", "Required of the bidder",
                                                 "Document to be submitted"))]]  # fmt: skip
        for number, (wanted, papers) in enumerate(self.asked_papers(), start=1):
            lines.append([[Run(str(number))], wanted, [Run(papers or "-")]])
        self.table(lines, [9, 56, 35], [CENTRE, LEFT, LEFT], header=1)

    def asked_papers(self) -> Iterator[tuple[list[Run], str]]:
        """What the bidders must show, and the papers for it."""
        names = load_document_types()
        for row in self.content.requirements:
            papers = [
                names[d].name if d in names else str(d).replace("_", " ")
                for d in row.get("documents") or []
            ]
            wanted = _limits_bold(str(row["title"]) + _asked(row, self.content.tokens),
                                  self.content.tokens)  # fmt: skip
            if row.get("custom"):  # the officer's own requirement, explained by them
                note = str((row.get("params") or {}).get("note") or "")
                wanted = [Run(row["title"] + (f"\n{note}" if note else ""), False, REQUIREMENTS)]
            yield wanted, "\n".join(papers)

    def schedule_b(self) -> None:
        works, setup = self.content.works, self.content.setup
        titles = {w.key: w.title for w in setup.work_types}
        form = setup.format.schedule_b
        keys = [c.key for c in form.columns]
        aligns = [_ALIGN[k] for k in keys]
        several = len(works) > 1
        for number, (key, items) in enumerate(works.items(), start=1):
            if several:
                p = self.paragraph(
                    [Run(form.sub_work.format(n=number, title=titles[key]), True)], LEFT
                )
                p.paragraph_format.keep_with_next = True
            lines = [[[_bold(c.title)] for c in form.columns]]
            lines += [
                [[Run(_cell(item, k), False, ITEMS if k in _TYPED else "")] for k in keys]
                for item in items
            ]
            name = form.sub_total.format(n=number) if several else form.total
            last = {"item": name, "amount": figure(total(items))}
            lines.append([[_bold(last[k])] if k in last else [] for k in keys])
            self.table(lines, [c.width for c in form.columns], aligns, header=1, size=SMALL)
        exact = grand_total(works)
        if several:
            self.closing(form.grand_total, exact)
        say = rounded(exact)
        self.closing(form.say, Decimal(say))
        words = total_words(say)
        words = words if form.words_upper else words.capitalize()
        self.closing_line(form.words.format(words=words))
        self.specifications(works, titles if several else {})

    def closing(self, label: str, amount: Decimal) -> None:
        self.closing_line(f"{label} Rs. {figure(amount)}")

    def closing_line(self, text: str) -> None:
        self.paragraph([Run(text, True)], RIGHT)
        self.content.printed.append(text)

    def specifications(self, works: dict[str, list[Item]], titles: dict[str, str]) -> None:
        """The detailed specification of the items that have one."""
        lines = [[[_bold(h)] for h in ("Item", "Specification code", "Technical specification")]]
        for key, items in works.items():
            for item in (i for i in items if i.specification):
                name = f"{titles[key]} {item.number}" if titles else str(item.number)
                lines.append([[Run(name)], [Run(item.spec_code or "-", False, ITEMS)],
                              [Run(item.specification, False, ITEMS)]])  # fmt: skip
        if len(lines) > 1:
            p = self.paragraph([Run("Detailed technical specifications", True)], CENTRE)
            p.paragraph_format.keep_with_next = True
            self.table(lines, [12, 20, 68], [CENTRE, LEFT, LEFT], header=1, size=SMALL)

    # --- the whole document -------------------------------------------------------------

    def watermark(self, text: str) -> None:
        add_watermark(self.doc, text)

    def bytes(self) -> bytes:
        self._close_section()
        if self._after_table():
            self._spacer()
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()


def add_watermark(doc: Any, text: str) -> None:
    for number, section in enumerate(doc.sections):
        header = section.header
        if number and header.is_linked_to_previous:
            continue  # it shows the header of the section before
        p = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
        p._p.append(parse_xml(_WATERMARK.format(ns=_NS, text=text)))


_ALIGN = {"number": CENTRE, "quantity": RIGHT, "item": LEFT, "rate": RIGHT, "rate_words": LEFT,
          "unit": CENTRE, "amount": RIGHT}  # fmt: skip


# What the officer typed of an item; the rest is worked out
_TYPED = ("quantity", "item", "rate", "unit")
ITEMS, REQUIREMENTS = "items", "requirements"  # the fields the drawn tables show

_LIMIT = (r"\d+(?:\.\d+)?% of [^(,]{1,60}\(Rs\. [\d,.]+/-\)|Rs\. [\d,.]+/-"
          r"|last [\d.]+ years|class [A-E][-\d]* or above")  # fmt: skip


def _limits_bold(text: str, tokens: dict[str, str]) -> list[Run]:
    """What is asked of a bidder, with its amounts, years and class in bold."""
    wanted = class_wanted(tokens)
    pattern = f"({re.escape(wanted)}|{_LIMIT})" if wanted else f"({_LIMIT})"
    return [
        Run(part, i % 2 == 1, REQUIREMENTS if i % 2 else "")
        for i, part in enumerate(re.split(pattern, text)) if part
    ]  # fmt: skip


def _cell(item: Item, column: str) -> str:
    return {
        "number": lambda: str(item.number),
        "quantity": lambda: figure(item.quantity, 3),
        "item": lambda: item.description,
        "rate": lambda: figure(item.rate),
        "rate_words": lambda: rate_words(item.rate),
        "unit": lambda: item.unit,
        "amount": lambda: figure(item.amount),
    }[column]()


def _is_heading(runs: list[Run]) -> bool:
    return any(r.text.strip() for r in runs) and all(r.bold or not r.text.strip() for r in runs)


def _bold(text: str) -> Run:
    return Run(text, True)


END = "end:"  # Run.page "end:notice": the page a section ends on


def start_of(section: str) -> str:
    return f"s_{section}"


def end_of(section: str) -> str:
    return f"e_{section}"


def add_run(paragraph: Any, run: Run) -> list[Any]:
    """The text as a run of Word, or a page number as a field."""
    if not run.page:
        return [paragraph.add_run(run.text)]  # python-docx turns \n and \t into Word's own
    if run.page == PAGES:
        return parts.field(paragraph, "NUMPAGES", run.text)
    ends = run.page.startswith(END)
    place = end_of(run.page.removeprefix(END)) if ends else start_of(run.page)
    return parts.field(paragraph, f"PAGEREF {place}", run.text)


LINE = 84  # characters of normal text on one line of the page
MOST_LINES = 16  # a row with more may be split over two pages
# An amount with its "/-" stays in one piece; a long number like SR/C/HA/12/2026-27 may be broken.
_WORD = re.compile(r"[\d,.]+/-|[^\s/]+")


def _shares(rows: list[list[list[Run]]], columns: int) -> list[float]:
    """Each column has room for its longest word; what is left goes to the longest texts."""
    texts = [
        ["".join(r.text for r in row[i]) for row in rows if i < len(row)] for i in range(columns)
    ]
    words = [max((len(w) for t in column for w in _WORD.findall(t)), default=1) for column in texts]
    least = [min(n, 24) * 1.15 + 3.5 for n in words]
    whole = [min(max(map(len, column), default=1), 200) for column in texts]
    left = max(LINE - sum(least), 0)
    return [a + left * b / (sum(whole) or 1) for a, b in zip(least, whole, strict=True)]


def _lines(cells: list[list[Run]], shares: Sequence[float]) -> float:
    """About how many lines high a row is."""
    whole = sum(shares)
    return max(
        (sum(len(r.text) for r in cell) / (LINE * share / whole)
         for cell, share in zip(cells, shares, strict=False)), default=0,
    )  # fmt: skip


def _repeat(row: Any) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def _years(tokens: dict[str, str]) -> Decimal | None:
    """The time limit in years, as the bid checks count it (TenderFacts.years)."""
    found = re.fullmatch(r"(\d{1,3}) (Day|Month|Year)s?", tokens.get("time_limit", ""))
    if not found or not int(found[1]):
        return None
    return Decimal(found[1]) / {"Day": 365, "Month": 12, "Year": 1}[found[2]]


def _asked(row: dict[str, Any], tokens: dict[str, str]) -> str:
    """The limits of a requirement in words, worked out for this tender's estimated cost."""
    params, check = row.get("params") or {}, row.get("check")
    cost = Decimal(tokens["estimated_cost_number"])

    def share(percent: Any) -> str:
        amount = rounded(cost * Decimal(str(percent)) / 100)
        return f"{percent:g}% of the estimated cost (Rs. {amount}/-)"

    percent = params.get("percent_of_estimated_cost")
    if check in ("average_turnover", "maximum_turnover") and percent:
        years = params.get("turnover_years")
        text = f": at least {share(percent)}"
        if params.get("percent_of") == "yearly_value" and (part := _years(tokens)):
            amount = rounded(cost / part * Decimal(str(percent)) / 100)
            text = f": at least {percent:g}% of this work's value in one year (Rs. {amount}/-)"
        return text + (f", in the last {years:g} years" if years else "")
    if check in ("similar_works", "verified_experience"):
        names = (("one_work_percent", "one work"), ("two_works_percent", "two works"),
                 ("three_works_percent", "three works"))  # fmt: skip
        parts, least = [], 1000.0
        for key, name in names:
            percent = params.get(key)
            if percent and percent < least:  # two works as large as the one ask nothing new
                parts.append(f"{name} of {share(percent)}")
                least = percent
        years = params.get("similar_work_lookback_years")
        text = f": {', or '.join(parts)}" if parts else ""
        return text + (f", completed in the last {years:g} years" if years and parts else "")
    if check == "bid_capacity" and (m := params.get("M")):
        return f": (A x N x {m:g}) - B, at least Rs. {rounded(cost)}/-"
    if check == "pwd_registration" and (c := params.get("required_class")):
        return f": class {c} or above"
    return ""


def _own(block: Block, here: set[str]) -> Block:
    """A page of a section that is not in this document (the notice refers to the DTP's) stays a
    plain number: a field would have nothing to point to."""

    def own(run: Run) -> Run:
        kept = run.page in here or (run.page == PAGES and len(here) > 1)
        return run if kept or not run.page else replace(run, page="")

    block.runs = [own(r) for r in block.runs]
    for row in block.rows:
        for cell in row:
            cell[:] = [own(r) for r in cell]
    return block


def build(
    clauses: list[Printed], style: Path, content: Content,
    watermark: str | None = None, marked: bool = False,
) -> bytes:  # fmt: skip
    """BlankError if a clause needs a value that is not there."""
    writer = _Writer(style, content, marked)
    if content.setup.format.look:
        from app.modules.drafting.documents.docx_styled import StyledWriter  # it builds on this

        writer = StyledWriter(style, content, marked)
    current = None
    here = {clause.section for clause in clauses}
    for clause in clauses:
        if clause.section != current:
            section = content.setup.format.section(clause.section)
            writer.new_page = current is not None and section is not None and section.page_break
            writer.section(clause.section)
            current = clause.section
        writer.clause(clause.title, [_own(b, here) for b in parse(clause.text, content.tokens)])
    if watermark:
        writer.watermark(watermark)
    return writer.bytes()
