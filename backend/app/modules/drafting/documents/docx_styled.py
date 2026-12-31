"""The Word document of a format whose look was measured in its published PDF (look.py).

The same clauses and drawn tables as docx_build.py, with the published fonts, spacing, columns
and page settings. Section starts are bookmarks and the page numbers in the index are fields, so
they stay right when an officer edits the document afterwards.
"""

import copy
import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from docx.enum.table import WD_ALIGN_VERTICAL, WD_ROW_HEIGHT_RULE
from docx.enum.text import WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from app.modules.drafting.documents import docx_parts as parts
from app.modules.drafting.documents.docx_build import (
    _TYPED,
    CENTRE,
    ITEMS,
    JUSTIFY,
    LEFT,
    RIGHT,
    Content,
    _bold,
    _cell,
    _is_heading,
    _repeat,
    _Writer,
    add_run,
    end_of,
    start_of,
)
from app.modules.drafting.documents.items import figure, grand_total, rounded, total, total_words
from app.modules.drafting.documents.look import HeadLook, Look, TableLook
from app.modules.drafting.documents.markup import Block, Merged, Run
from app.modules.drafting.documents.pdf_export import mark

_ALIGNS = {"l": LEFT, "c": CENTRE, "r": RIGHT, "j": JUSTIFY}
_NUMBERED = re.compile(r"\d{1,3}\.")  # starts a row; "1)" and "(a)" stay inside one
_SUBTITLE = re.compile(r"(\d{1,2}\.\d{1,2}(?: [A-Z](?= ))?)\s+")
_LETTERED = re.compile(r"([A-Z])\.\s+(.+)", re.DOTALL)
_ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii")


class StyledWriter(_Writer):
    def __init__(self, style: Path, content: Content, marked: bool) -> None:
        super().__init__(style, content, marked)
        self.looks = content.setup.format.look
        self.folder = style.parent
        self.look = Look()
        self.box: Any = self.doc  # where paragraphs go: the page, or a cell
        self.fresh: Any = None  # a new cell's own empty paragraph
        self.under = False  # below a list line
        self.tables_seen = 0
        self.gap: float = 0  # space the last table wants below it
        self.numbered_table: Any = None
        self.notes: Any = None
        body = self.doc.element.body
        settings = [s._sectPr for s in self.doc.sections]
        self.settings = {"body": copy.deepcopy(settings[-1])}
        for number, key in enumerate(self.looks.front):
            own = self.front_pages[min(number, len(self.front_pages) - 1)]
            self.settings[key] = copy.deepcopy(own)
        self.settings["wide"] = parts.turned_page(copy.deepcopy(settings[-1]))
        self.part = ""
        self.end = body[-1]

    # --- sections and clauses -----------------------------------------------------------

    def section(self, key: str) -> None:
        self._next_section(key)
        self.numbered_table = None
        look = self.looks.of(key)
        part = key if key in self.looks.front else "wide" if look.wide else "body"
        if self.part and part != self.part:
            self._new_part()
        self.part = part

    def _written(self, paragraph: Any) -> None:
        if self.waiting and self.marked:
            run = paragraph.add_run(mark(self.waiting))
            run.font.size, run.font.color.rgb = Pt(1), RGBColor(255, 255, 255)
        super()._written(paragraph)

    def _new_part(self) -> None:
        """From here on another header and footer, or the page turned: on a new page."""
        previous = self.doc.element.body[-1].getprevious()
        if previous is None or previous.tag != qn("w:p"):
            self._spacer()
            previous = self.doc.element.body[-1].getprevious()
        previous.get_or_add_pPr().append(copy.deepcopy(self.settings[self.part]))
        self.new_page = False
        self.gap = 0

    def clause(self, title: str, blocks: list[Block]) -> None:
        self.look = self.looks.of(self.key, title)
        self.under, self.tables_seen = False, 0
        if self.look.shape and blocks and blocks[0].kind == "page":
            self.block(blocks.pop(0))
        if self.look.emblem and self.looks.emblem:
            p = self.paragraph([], CENTRE)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            p.add_run().add_picture(
                str(self.folder / self.looks.emblem), height=Pt(self.look.emblem)
            )
        shape = getattr(self, f"_{self.look.shape}_clause") if self.look.shape else self._blocks
        shape(blocks)

    def _blocks(self, blocks: list[Block]) -> None:
        for block in blocks:
            self.block(block)

    # --- paragraphs ---------------------------------------------------------------------

    def paragraph(self, runs: list[Run], align: Any = JUSTIFY, size: Any = None) -> Any:
        if self.fresh is not None:
            p, self.fresh = self.fresh, None
        else:
            p = self.box.add_paragraph()
        self._written(p)
        shape = p.paragraph_format
        p.alignment = align
        if self.look.bold:
            runs = [_strong(r) for r in runs]
        if self.box is self.doc:
            if self.new_page:
                shape.page_break_before, self.new_page, self.gap = True, False, 0
            elif self.gap:
                shape.space_before, self.gap = Pt(self.gap), 0
        self._space(p, self.look.line, self.look.after)
        if _is_heading(runs):
            shape.keep_with_next = True  # a heading is never last on a page
        self._write(p, runs, size.pt if size is not None else self.look.size)
        return p

    def _space(self, paragraph: Any, line: float | None, after: float | None) -> None:
        shape = paragraph.paragraph_format
        if line:
            shape.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
            shape.line_spacing = Pt(line)
        if after is not None:
            shape.space_after = Pt(after)

    def _write(
        self, paragraph: Any, runs: list[Run], size: float | None, font: str = "",
        small: float | None = None,
    ) -> None:  # fmt: skip
        for run in runs:
            for made in add_run(paragraph, run):
                bold = self.is_bold(run)
                made.bold = bold or None
                made.italic = run.italic or None
                made.underline = run.underline or None
                if run.red:
                    made.font.color.rgb = RGBColor(255, 0, 0)
                own = (small or self.look.small or size) if run.small else size
                parts.set_font(made, font or self.look.font, own, bold)
                self.mark_entered(made, run)

    def _spacer(self) -> None:
        p = self.doc.add_paragraph()
        shape = p.paragraph_format
        shape.space_after = shape.space_before = Pt(0)
        shape.line_spacing_rule, shape.line_spacing = WD_LINE_SPACING.EXACTLY, Pt(2)

    def _headline(self, runs: list[Run], head: HeadLook, align: Any, bold: bool) -> Any:
        bold = bold if head.bold is None else head.bold
        said = [replace(r, bold=r.bold or bold, underline=r.underline or head.underline)
                for r in runs]  # fmt: skip
        p = self.paragraph([], align)
        self._write(p, said, head.size or self.look.size, head.font)
        self._space(p, head.line, head.after)
        if _is_heading(said):
            p.paragraph_format.keep_with_next = True  # never last on a page
        if head.left:
            p.paragraph_format.left_indent = Pt(head.left)
        if head.rule:
            parts.rule(p, head.rule)
        return p

    def block(self, block: Block) -> None:
        look = self.look
        if block.kind == "page":
            self.new_page = True
        elif block.kind == "drawn":
            getattr(self, block.name)()
        elif block.kind == "table":
            self.styled_table(block.rows, self._table_look())
        elif block.kind == "space":
            p = self.paragraph([], LEFT)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            p.paragraph_format.line_spacing = Pt(block.points)
            p.paragraph_format.space_after = Pt(0)
        elif block.kind == "rule":
            p = self.paragraph([], LEFT)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            p.paragraph_format.line_spacing = Pt(6)
            parts.rule(p)
        elif block.kind == "heading":
            align = LEFT if look.shape == "notes" else CENTRE
            p = self._headline(block.runs, look.heading, align, True)
            p.paragraph_format.keep_with_next = True
        elif block.kind == "centre":
            self._headline(block.runs, look.centre, CENTRE, False)
        elif block.kind == "right":
            above = self.last
            p = self.paragraph(block.runs, CENTRE if look.right else RIGHT)
            p.paragraph_format.left_indent = Pt(look.right) if look.right else None
            if above is not None and self.box is self.doc:
                above.paragraph_format.keep_with_next = True  # a signature stays together
        elif block.kind == "list":
            self._list_line(block)
        else:
            self._text(block.runs)

    def _list_line(self, block: Block) -> None:
        look = self.look
        bold = _is_heading(block.runs) or look.bold_numbers
        red = all(r.red for r in block.runs)
        p = self.paragraph([Run(f"{block.marker}\t", bold, red=red), *self._headed(block.runs)])
        shape = p.paragraph_format
        left, text = 0.0, look.indent
        if look.nested and block.marker.startswith("("):
            left, text = look.nested, look.nested + 26
        shape.left_indent = Pt(text if look.hanging else left)
        shape.first_line_indent = -Pt(text - left) if look.hanging else None
        shape.tab_stops.add_tab_stop(Pt(text))
        self.under = look.under

    def _headed(self, runs: list[Run]) -> list[Run]:
        if not (self.look.underline_headings and _is_heading(runs)):
            return runs
        return [replace(r, underline=True) for r in runs]

    def _text(self, runs: list[Run]) -> None:
        # "**1.4 OPENING OF TENDERS:**" is a numbered line as well
        numbered = _SUBTITLE.match(runs[0].text) if _is_heading(runs) else None
        if numbered:
            rest = replace(runs[0], text=runs[0].text[numbered.end() :])
            self._list_line(Block("list", [rest, *runs[1:]], numbered[1]))
            return
        # A justified line that ends in a line break would be stretched over the page.
        p = self.paragraph(self._headed(runs), LEFT if any("\n" in r.text for r in runs)
                           or _is_heading(runs) else JUSTIFY)  # fmt: skip
        if self.under:
            p.paragraph_format.left_indent = Pt(self.look.indent)
        elif self.look.first_line and not _is_heading(runs):
            p.paragraph_format.first_line_indent = Pt(self.look.first_line)

    # --- tables -------------------------------------------------------------------------

    def _table_look(self) -> TableLook:
        given = self.look.tables
        self.tables_seen += 1
        return given[min(self.tables_seen, len(given)) - 1] if given else TableLook()

    def styled_table(self, rows: list[list[list[Run]]], look: TableLook) -> Any:
        self.under = False
        columns = max(len(r) for r in rows)
        widths = look.widths
        if len(widths) != columns:  # not measured: by the length of the texts, as elsewhere
            made = self.table(rows, header=look.head, size=Pt(look.size) if look.size else None)
            self.gap = look.after or 8
            return made
        made = self._new_table(len(rows), look, widths)
        self._fill(made, rows, look, columns)
        self.gap = look.after
        return made

    def _new_table(self, rows: int, look: TableLook, widths: list[float]) -> Any:
        if self.new_page or self._after_table():
            # A table can't start a page by itself, nor follow another directly
            gap, self.gap = self.gap, 0
            p = self._helper_line()
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            p.paragraph_format.line_spacing = Pt(max(gap, 1))
            p.paragraph_format.space_after = p.paragraph_format.space_before = Pt(0)
            self.gap = 0
        made = self.doc.add_table(rows=rows, cols=len(widths))
        made.autofit = False
        parts.borders(made, look.kind)
        parts.place_table(made, look.left, sum(widths), look.pad)
        for column, width in zip(made.columns, widths, strict=True):
            column.width = Pt(width)
            for cell in column.cells:
                cell.width = Pt(width)
        for number, height in enumerate(look.heights[:rows]):
            if height:
                made.rows[number].height = Pt(height)
                made.rows[number].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        for number in range(min(look.head, rows)):
            _repeat(made.rows[number])
        return made

    def _fill(self, made: Any, rows: list[list[list[Run]]], look: TableLook, columns: int) -> None:
        grid = [[made.cell(r, c) for c in range(columns)] for r in range(len(rows))]
        origins = _origins(rows, columns)
        for (r, c), (last_r, last_c) in _areas(origins).items():
            cell = grid[r][c]
            if (last_r, last_c) != (r, c):
                cell = cell.merge(grid[last_r][last_c])
            head = r < look.head
            runs = rows[r][c] if c < len(rows[r]) else []
            align = CENTRE if head else _ALIGNS[look.aligns[c]] if look.aligns else LEFT
            self._cell_text(cell, runs, look, align)
            if head and look.fill:
                parts.shade(cell, look.fill)
            if look.middle or head:
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            self.content.printed.append("".join(x.text for x in runs))

    def _cell_text(self, cell: Any, runs: list[Run], look: TableLook, align: Any) -> Any:
        p = cell.paragraphs[0]
        for more in cell.paragraphs[1:]:  # left behind by the merged cells
            more._p.getparent().remove(more._p)
        if align == JUSTIFY and any("\n" in r.text for r in runs):
            align = LEFT  # or its short lines would be stretched
        p.alignment = align
        self._space(p, look.line, 0)
        self._write(p, runs, look.size or self.look.size, look.font, look.small)
        self._written(p)
        return p

    # --- clauses that are one table -----------------------------------------------------

    def _in_cell(self, cell: Any, blocks: list[Block]) -> None:
        self.box, self.fresh = cell, cell.paragraphs[0]
        self._blocks(blocks)
        self.box, self.fresh = self.doc, None

    def _notes_clause(self, blocks: list[Block]) -> None:
        """The printed B-1 form: what a clause is about stands small, left of its text."""
        look = self._table_look()
        heads = [b for b in blocks if b.kind == "heading"]
        rest = [b for b in blocks if b.kind != "heading"]
        note: list[Run] = []
        first = rest[0] if len(rest) > 1 else None
        if (first and first.kind == "paragraph" and _is_heading(first.runs)
                and not first.text.startswith("Clause")):  # fmt: skip
            note = [Run(r.text) for r in rest.pop(0).runs]
        if self._goes_on():
            self.notes.add_row()
        else:
            self.notes = self._new_table(1, look, look.widths)
        row = self.notes.rows[-1]
        self._cell_text(row.cells[0], note, look, JUSTIFY)
        self._in_cell(row.cells[1], [*heads, *rest])
        self.gap = look.after

    def _goes_on(self) -> bool:
        """The clause before ended with the same table."""
        last = self.doc.element.body[-1].getprevious()
        return self.notes is not None and last is self.notes._tbl and not self.waiting

    def _numbered_clause(self, blocks: list[Block]) -> None:
        """Every numbered paragraph is a row; the table goes on over the section's clauses."""
        look = self._table_look()
        cell: Any = None
        for block in blocks:
            lettered = _LETTERED.fullmatch(block.text) if block.kind == "paragraph" else None
            number = block.marker if _NUMBERED.fullmatch(block.marker) else ""
            starts = block.kind == "heading" or number or lettered or cell is None
            if not starts:
                self.box = cell
                self.block(block)
                continue
            if self.numbered_table is None:
                self.numbered_table = self._new_table(1, look, look.widths)
            else:
                self.numbered_table.add_row()
            row = self.numbered_table.rows[-1]
            if block.kind == "heading":
                cell = row.cells[0].merge(row.cells[1])
                self._in_cell(cell, [block])
                cell = None
                continue
            text = block.runs
            if lettered and _is_heading(text):
                number, text = f"{lettered[1]}.", [Run(lettered[2], True, italic=True)]
            self._cell_text(row.cells[0], [Run(number, _is_heading(text))], look, CENTRE)
            cell = row.cells[1]
            self._in_cell(cell, [Block("paragraph", text)])
        self.box = self.doc
        self.gap = look.after

    def _turned_clause(self, blocks: list[Block]) -> None:
        """A wide form printed upwards on an upright page: each line of text is a column, and
        the columns of the form are rows, the first one at the bottom."""
        look = self._table_look()
        lines = [b for b in blocks if b.kind in ("heading", "centre", "paragraph")]
        form = next(b.rows for b in blocks if b.kind == "table")
        count = max(len(r) for r in form)
        given = look.heights  # of the lines, then of the form's rows
        if len(given) != len(lines) + len(form) or len(look.widths) != count:
            self._blocks(blocks)  # not the form that was measured: its text was changed
            return
        made = self._new_table(count, look.model_copy(update={"heights": look.widths[::-1]}), given)
        for number, line in enumerate(lines):
            sides = ("top", "left", "bottom", "right")  # the last line's right one is the form's
            for row in range(count):
                for side in sides[: 3 if number == len(lines) - 1 else 4]:
                    parts.cell_border(made.cell(row, number), side, "nil")
            cell = made.cell(0, number).merge(made.cell(count - 1, number))
            bold = [Run(r.text, True, r.value) for r in line.runs]
            align = LEFT if line.kind == "paragraph" else CENTRE
            self._cell_text(cell, bold, look.model_copy(update={"size": self.look.size}), align)
            parts.upwards(cell)
        for (r, c), (last_r, last_c) in _areas(_origins(form, count)).items():
            low, high = made.cell(count - 1 - c, len(lines) + r), None
            if (last_r, last_c) != (r, c):
                high = made.cell(count - 1 - last_c, len(lines) + last_r)
            cell = low if high is None else low.merge(high)
            runs = form[r][c] if c < len(form[r]) else []
            self._cell_text(cell, runs, look, CENTRE)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            parts.upwards(cell)
            self.content.printed.append("".join(x.text for x in runs))
        if self.look.stamp:
            first = self.doc.element.body[-1].getprevious().getprevious()
            anchor = next(p for p in self.doc.paragraphs if p._p is first)
            parts.stamp(anchor, self.look.stamp, self.look.font, 318, 235, 48, 196)
        self.gap = look.after

    def _index_clause(self, blocks: list[Block]) -> None:
        """The index with its title and the name of work above it, and the note below."""
        at = next(i for i, b in enumerate(blocks) if b.kind == "drawn")
        look = self._table_look()
        layout, shown = self.content.layout, []
        for s in self.content.setup.format.sections:
            if s.in_index and (layout is None or s.key in layout.starts):
                shown.append(s)
        groups: list[list[Any]] = []
        for s in shown:
            if groups and s.number and groups[-1][0].number == s.number:
                groups[-1].append(s)
            else:
                groups.append([s])
        after = [b for b in blocks[at + 1 :] if b.kind == "paragraph"][:1]
        rows = 4 + len(shown) + len(after)
        plain = look.model_copy(update={"head": 0})
        made = self._new_table(rows, plain, look.widths)

        def put(row: int, first: int, last: int, runs: list[Run], align: Any = CENTRE,
                size: float | None = None, down: int = 0, fill: bool = False) -> None:  # fmt: skip
            cell = made.cell(row, first)
            if last != first or down:
                cell = cell.merge(made.cell(row + down, last))
            self._cell_text(cell, runs, look.model_copy(update={"size": size or look.size}), align)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            if fill:
                parts.shade(cell, look.fill or "BFBFBF")
            self.content.printed.append("".join(r.text for r in runs))

        above = [b for b in blocks[:at] if b.runs]
        put(0, 1, 4, [_strong(r) for r in above[0].runs], size=self.look.heading.size)
        put(1, 1, 5, [_strong(r) for r in above[1].runs], LEFT)
        put(2, 1, 1, [_bold("Sr.\nNo.")], down=1, fill=True)
        put(2, 2, 2, [_bold("Description")], down=1, fill=True)
        put(2, 3, 4, [_bold("Page Nos.")], fill=True)
        put(3, 3, 3, [_bold("From")], fill=True)
        put(3, 4, 4, [_bold("To")], fill=True)
        row = 4
        ends = self._ends()
        for number, group in enumerate(groups, start=1):
            put(row, 1, 1, [_bold(str(number))], down=len(group) - 1)
            for place, s in enumerate(group):
                name = s.index_title or s.title
                name = f"{_ROMAN[place]}) {name}" if len(group) > 1 else name
                put(row, 2, 2, [_bold(name)], LEFT)
                first, last = (layout.starts[s.key], ends[s.key][1]) if layout else (100, 100)
                put(row, 3, 3, [])
                put(row, 4, 4, [])
                for column, code, page in ((3, start_of(s.key), first), (4, ends[s.key][0], last)):
                    p = made.cell(row, column).paragraphs[0]
                    for run in parts.field(p, f"PAGEREF {code}", str(page)):
                        run.bold = True
                        parts.set_font(run, look.font or self.look.font, look.size, True)
                row += 1
        for block in after:
            put(row, 2, 2, [_strong(r) for r in block.runs], LEFT)
        self.gap = look.after
        self._blocks([b for b in blocks[at + 1 :] if b not in after])

    def _ends(self) -> dict[str, tuple[str, int]]:
        """The end of each section in the index: that of the last one before the next entry, so
        a part that has no line of its own belongs to the one before it."""
        layout = self.content.layout
        pages = layout.ends() if layout else {}
        out: dict[str, tuple[str, int]] = {}
        entry = ""
        for s in self.content.setup.format.sections:
            if layout and s.key not in layout.starts:
                continue
            entry = s.key if s.in_index else entry
            if entry:
                out[entry] = (end_of(s.key), pages.get(s.key, 100))
        return out

    # --- the drawn tables ---------------------------------------------------------------

    def index_table(self) -> None:  # drawn by _index_clause, which knows its title and note
        raise ValueError("look: the index needs shape: index")

    def requirements_table(self) -> None:
        lines = [[[_bold("Sr.\nNo.")], [_bold("Brief detailed of document required")]]]
        for number, (wanted, papers) in enumerate(self.asked_papers(), start=1):
            shown = [Run(f"\nDocument: {papers}")] if papers else []
            lines.append([[Run(str(number))], [*wanted, *shown]])
        self.styled_table(lines, self._table_look())

    def schedule_b(self) -> None:
        works, setup = self.content.works, self.content.setup
        form, look = setup.format.schedule_b, self._table_look()
        titles = {w.key: w.title for w in setup.work_types}
        keys = [c.key for c in form.columns]
        several = len(works) > 1
        for number, (key, items) in enumerate(works.items(), start=1):
            if several:
                self._text([Run(form.sub_work.format(n=number, title=titles[key]), True)])
            rows = [[[_plain(c.title)] for c in form.columns]]
            rows += [
                [[Run(_cell(item, k), False, ITEMS if k in _TYPED else "")] for k in keys]
                for item in items
            ]
            name = form.sub_total.format(n=number) if several else form.total
            rows.append(self._sum_row(keys, name, figure(total(items))))
            made = self.styled_table(rows, look)
            for cell in made.rows[0].cells:
                parts.cell_border(cell, "top")
                parts.cell_border(cell, "bottom")
            amount = made.rows[-1].cells[keys.index("amount")]
            parts.cell_border(amount, "top")
            parts.cell_border(amount, "bottom", "double")
        exact = grand_total(works)
        say = rounded(exact)
        words = total_words(say)
        words = words if form.words_upper else words.capitalize()
        rows = [self._sum_row(keys, form.grand_total, figure(exact))] if several else []
        last = self._sum_row(keys, form.say, f"{say}.00", italic=True)
        last[keys.index("item")] = [Run(form.words.format(words=words), True)]
        made = self.styled_table([*rows, last], look.model_copy(update={"head": 0}))
        parts.cell_border(made.rows[-1].cells[keys.index("amount")], "bottom", "double")
        self.specifications(works, titles if several else {})

    @staticmethod
    def _sum_row(
        keys: Sequence[str], name: str, amount: str, italic: bool = False
    ) -> list[list[Run]]:
        """The name stands right before the amount, over the columns between."""
        row: list[list[Run]] = [[] for _ in keys]
        at = keys.index("item") + 1
        row[at] = [Run(name, True, italic=italic)]
        for column in range(at + 1, keys.index("amount")):
            row[column] = Merged("<")
        row[keys.index("amount")] = [Run(amount, True)]
        return row

    def finish(self) -> None:
        settings = self.doc.element.body[-1]
        if self._after_table():
            self._spacer()
        settings.getparent().replace(settings, self.settings[self.part or "body"])

    def bytes(self) -> bytes:
        self.finish()
        return super().bytes()


def _strong(run: Run) -> Run:
    return replace(run, bold=True)


def _plain(text: str) -> Run:
    return Run(text)


def _origins(rows: list[list[list[Run]]], columns: int) -> list[list[tuple[int, int]]]:
    """For each cell, the one it is merged into (or itself)."""
    out: list[list[tuple[int, int]]] = []
    for r, row in enumerate(rows):
        line: list[tuple[int, int]] = []
        for c in range(columns):
            cell = row[c] if c < len(row) else []
            into = cell.into if isinstance(cell, Merged) else ""
            line.append(line[c - 1] if into == "<" and c else out[r - 1][c] if into == "^" and r
                        else (r, c))  # fmt: skip
        out.append(line)
    return out


def _areas(origins: list[list[tuple[int, int]]]) -> dict[tuple[int, int], tuple[int, int]]:
    """Each remaining cell with the last row and column it covers."""
    out: dict[tuple[int, int], tuple[int, int]] = {}
    for r, row in enumerate(origins):
        for c, origin in enumerate(row):
            last = out.get(origin, origin)
            out[origin] = (max(last[0], r), max(last[1], c))
    return out
