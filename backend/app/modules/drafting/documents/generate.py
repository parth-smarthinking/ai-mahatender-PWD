"""Make the DTP, notice and BOQ for one set of confirmed values, then prove they agree.

`produce` is the way in: `generate_word` for a draft with a setup (clauses -> Word -> PDF),
`generate` for the older drafts whose values are stamped on one old tender's PDF.

Generating is pure code: no AI touches the documents. Afterwards each file is read back with
a different reader than the one that wrote it, and every check is reported:

  * every value written can be found in the document (text read back, BOQ cells read back)
  * nothing of the old tender the blank was made from is left (template "must_not_contain")
  * the BOQ still is the NIC workbook: same version stamp, macros present
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.infrastructure.office.convert import only_text
from app.modules.drafting.documents import checks, docx_build
from app.modules.drafting.documents.assemble import Printed, values_used
from app.modules.drafting.documents.items import (
    grand_total,
    parse_items,
    parse_sub_works,
    rounded,
)
from app.modules.drafting.documents.markup import PAGE_OF, PAGES, BlankError, blanks
from app.modules.drafting.documents.pdf_export import Layout, measure, to_pdf
from app.modules.drafting.documents.pdf_fill import FillError, fill_pdf, pdf_text
from app.modules.drafting.documents.schedule import Drawn, draw_estimate_pages, pick_pages, splice
from app.modules.drafting.documents.template import DocumentDef, TenderTemplate
from app.modules.drafting.documents.values import asked, parse_amount, printable, setup_tokens
from app.modules.drafting.documents.xls_fill import fill_xls, has_macros, read_cells

PREVIEW_WATERMARK = "DRAFT - NOT APPROVED"

# Schedule B's heading and closing notes as the divisions' estimate software prints them
# (the same in every division that uses it); a template may give its own.
STANDARD_MEMO = (
    "Memorandum showing items of work to be carried out for Estimate No. :{estimate_no} - "
    "{name_of_work}"
)
STANDARD_CLOSING = [
    "Note :",
    "1. All the work shall be carried out as per Public Works Department (Electrical ) "
    "Specification for Electrical Work, Department Handbook and Other Specifications of "
    "Division or as directed.",
    "2. Rate quoted including clearance of the site (prior to commencement of work and its "
    "close) in all respects and goods",
    "Declaration by Contractor :",
    "1. I/We have seen the PWD Specifications.",
    "2. I/We had gone through the details specifications included in the tender and fully "
    "conversant with the specifications laid down for concerned items along with IS Code. "
    "IE Rules 1956 and NEC.",
    "3. I/We agree to carry out the work as per detail specifications.",
    "4. I/We agree tender for execution of work specified in schedule-B at ............ % "
    "ABOVE / BELOW / AT PAR of the estimated rates in schedule of rates on the work to be "
    "carried out as above. (Duly signed by the Contractor)",
]
# Printed in bold wherever they stand, like every amount and date
PERIODS = ("time_limit", "defect_liability", "defect_liability_after", "validity_days", "prebid")
# Blanks written from a field together with the kinds of work (values.py)
_WORKED_OUT = {
    "registration": "class_of_contractor", "registration_column": "class_of_contractor",
    "bidders": "class_of_contractor",
    "periods": "defect_liability", "periods_after": "defect_liability_after",
}  # fmt: skip
CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xls": "application/vnd.ms-excel",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


@dataclass
class Generated:
    files: dict[str, bytes] = field(default_factory=dict)
    # per document: [{field, page | cell, text}] — what was written where (for the preview)
    inserted: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)
    printed: list[dict[str, Any]] | None = None  # every clause as printed (generate_word)

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.checks)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def produce(
    template: TenderTemplate, values: dict[str, Any], watermark: str | None = None,
    clauses: list[Printed] | None = None,
) -> Generated:  # fmt: skip
    """All the documents of a draft, by the engine of its template."""
    if template.setup:
        return generate_word(template, values, clauses or [], watermark)
    return generate(template, values, watermark)


def generate_word(
    template: TenderTemplate, values: dict[str, Any], clauses: list[Printed],
    watermark: str | None = None,
) -> Generated:  # fmt: skip
    """The DTP and the notice from their clauses, as Word and PDF, and the BOQ.

    The DTP is laid out twice: the first copy only tells on which page each section starts and
    how many pages there are, which the second one prints in its index and certificate."""
    setup = template.setup
    assert setup is not None
    notice = [c for c in clauses if c.section == "notice"]
    if not notice:
        raise FillError(None, f"{template.title} has no clauses yet: they must be imported first")
    works, problem = parse_sub_works(values.get("items"), [w.key for w in setup.sub_works])
    if problem:
        raise FillError("items", problem)
    tokens = setup_tokens(setup, values)
    style = template.folder / setup.format.style
    fields = {n: _field_of(n, template) for n in tokens}
    kinds = {f.name: f.type for f in template.fields}
    important = frozenset(
        n for n, f in fields.items() if f and (kinds[f] in ("amount", "datetime") or f in PERIODS)
    )
    # A final document has no watermark, and no yellow either
    entered = frozenset(n for n, f in fields.items() if f or n in ("call_text", "work_title"))
    entered |= {docx_build.ITEMS, docx_build.REQUIREMENTS}

    def build(text: list[Printed], layout: Layout, *, measured: bool = False) -> _Built:
        pages = {PAGES: f"{layout.pages:02d}"}
        pages |= {f"{PAGE_OF}{s.key}": str(layout.starts.get(s.key, 0) or "-")
                  for s in setup.format.sections}  # fmt: skip
        content = docx_build.Content(
            setup, works, asked(values), {**tokens, **pages}, layout,
            important=important, entered=entered, highlight=watermark is not None,
        )  # fmt: skip
        try:
            docx = docx_build.build(text, style, content, watermark, marked=measured)
        except BlankError as exc:
            raise FillError(_field_of(exc.name, template), str(exc)) from exc
        return _Built(docx, to_pdf(docx), content)

    # Three digits everywhere, so that the real numbers can't need more room than these.
    guess = Layout(100, {s.key: 100 for s in setup.format.sections if _used(s.key, clauses)})
    layout = measure(build(clauses, guess, measured=True).pdf)
    dtp, short = build(clauses, layout), build(notice, layout)

    out = Generated(printed=[c.saved(dtp.content.tokens) for c in clauses])
    out.files = {"dtp": dtp.pdf, "dtp_docx": dtp.docx, "notice": short.pdf,
                 "notice_docx": short.docx}  # fmt: skip
    documents = []
    for name, made, text in (("dtp", dtp, clauses), ("notice", short, notice)):
        read = checks.Read.of(name, pdf_text(made.pdf), setup, made.docx)
        documents.append((read, text))
        shown = made.content.tokens
        out.inserted[name] = [
            {"field": _field_of(n, template) or n, "page": read.page_of(shown[n]), "text": shown[n]}
            for n in values_used(text)
            if shown[n].strip()
        ]
        out.checks += checks.text_checks(read, text, shown, made.content.printed)
        out.checks += checks.foreign_words(read, values, setup)
        out.checks.append(checks.page_check(read))
    out.checks.append(checks.index_check(layout, documents[0][0], clauses, dtp.content.tokens))
    out.checks += checks.consistent(documents, tokens)

    blank = template.blank("boq")
    boq, cells = fill_xls(blank, template.documents["boq"].cells, tokens)
    out.files["boq"], out.inserted["boq"] = boq, cells
    back = read_cells(boq, [tuple(c["cell"]) for c in cells] + [(1, 0)])
    stamp = read_cells(blank, [(1, 0)])[(1, 0)]
    out.checks += checks.boq_check(cells, back, stamp, has_macros(boq), rounded(grand_total(works)))
    return out


def check_docx(
    template: TenderTemplate, values: dict[str, Any], clauses: list[Printed],
    doc: str | None, data: bytes,
) -> list[dict[str, Any]]:  # fmt: skip
    """The checks for a DTP or notice that was edited in Word (None: tell which). Its pages may
    have moved, so clauses with page numbers in them are left out."""
    setup = template.setup
    assert setup is not None
    only_text(data)
    if doc is None:
        doc = checks.which_document(data, clauses, setup_tokens(setup, values))
    text = [c for c in clauses if doc == "dtp" or c.section == "notice"]
    text = [c for c in text if not any(n == PAGES or n.startswith(PAGE_OF) for n in blanks(c.text))]
    read = checks.Read.of(doc, pdf_text(to_pdf(data)), setup, data)
    return [
        *checks.text_checks(read, text, setup_tokens(setup, values), []),
        *checks.foreign_words(read, values, setup),
    ]


@dataclass(frozen=True)
class _Built:
    docx: bytes
    pdf: bytes
    content: docx_build.Content


def _used(section: str, clauses: list[Printed]) -> bool:
    return any(c.section == section for c in clauses)


def _field_of(blank: str, template: TenderTemplate) -> str | None:
    """The form's field a blank belongs to: {emd_words} is the EMD, {opening_date} the opening."""
    names = sorted((f.name for f in template.fields), key=len, reverse=True)
    blank = _WORKED_OUT.get(blank, blank)
    return next(
        (n for n in names if blank == n or blank.startswith(f"{n.removesuffix('_at')}_")), None
    )


def generate(
    template: TenderTemplate, values: dict[str, Any], watermark: str | None = None
) -> Generated:
    """Raises FillError / XlsFillError (with the field to fix) if a value can't be placed."""
    tokens = printable(values)
    out = Generated()
    for key, doc in template.documents.items():
        if doc.source:
            _from_pages(out, key, doc)
        elif doc.format == "pdf":
            drawn = _estimate_pages(template, doc, values, tokens, watermark)
            data, placed = fill_pdf(template.blank(key), template.slots(key), tokens, watermark)
            if drawn:
                data = splice(data, int(doc.estimate_pages["after"]), drawn.data)  # type: ignore[index]
            out.files[key] = data
            out.inserted[key] = [{"field": p.field, "page": p.page, "text": p.text} for p in placed]
            text = _flat(" ".join(pdf_text(data)))
            missing = [p.text for p in placed if _flat(p.text) not in text]
            if drawn:
                missing += [t for t in drawn.texts if _flat(t) not in text]
                first = int(doc.estimate_pages["after"]) + 1  # type: ignore[index]
                out.inserted[key].append(
                    {"field": "items", "page": first,
                     "text": f"Schedule B: {drawn.pages} page(s) from your items"}
                )  # fmt: skip
            out.checks.append(
                {
                    "document": key,
                    "check": "values_present",
                    "ok": not missing,
                    "detail": f"Not found after writing: {missing}" if missing else None,
                }
            )
            left = [s for s in doc.must_not_contain if s in text]
            out.checks.append(
                {
                    "document": key,
                    "check": "old_tender_removed",
                    "ok": not left,
                    "detail": f"From the old tender: {', '.join(left)}" if left else None,
                }
            )
        elif doc.format == "xls":
            data, cells = fill_xls(template.blank(key), doc.cells, tokens)
            out.files[key] = data
            out.inserted[key] = cells
            read = read_cells(data, [tuple(c["cell"]) for c in cells] + [(1, 0)])
            wrong = []
            for cell in cells:
                got = read[tuple(cell["cell"])]
                if isinstance(got, float):
                    ok = Decimal(str(got)) == parse_amount(cell["text"])
                else:
                    ok = str(got).rstrip() == cell["text"]
                if not ok:
                    wrong.append(cell["cell"])
            out.checks.append(
                {
                    "document": key,
                    "check": "values_present",
                    "ok": not wrong,
                    "detail": f"Cells read back differently: {wrong}" if wrong else None,
                }
            )
            original = read_cells(template.blank(key), [(1, 0)])[(1, 0)]
            intact = read[(1, 0)] == original and has_macros(data)
            out.checks.append(
                {
                    "document": key,
                    "check": "boq_format_intact",
                    "ok": intact,
                    "detail": None if intact else "BOQ version stamp or macros changed",
                }
            )

    # The same value must read the same everywhere (code formats it once; this proves it).
    for name in ("estimated_cost", "emd", "security_deposit"):
        if name in tokens:
            forms = {tokens[name], tokens.get(f"{name}_2dp"), tokens.get(f"{name}_plain")}
            where = [
                k for k, items in out.inserted.items() if any(i["field"] == name for i in items)
            ]
            printed = {
                k: any(
                    any(f and f in i["text"] for f in forms)
                    or i["text"] == tokens.get(f"{name}_number")
                    for i in out.inserted[k]
                    if i["field"] == name
                )
                for k in where
                if template.documents[k].format == "pdf"
            }
            bad = [k for k, ok in printed.items() if not ok]
            out.checks.append(
                {
                    "document": "all",
                    "check": f"{name}_consistent",
                    "ok": not bad,
                    "detail": f"Differs in: {bad}" if bad else None,
                }
            )
    return out


def _estimate_pages(
    template: TenderTemplate,
    doc: DocumentDef,
    values: dict[str, Any],
    tokens: dict[str, str],
    watermark: str | None,
) -> Drawn | None:
    """Draw Schedule B (and specifications) from the items; sets the DTP's page count."""
    if not doc.estimate_pages:
        return None
    items_field = next(f.name for f in template.fields if f.type == "items")
    items, problem = parse_items(values.get(items_field))
    if problem:
        raise FillError(items_field, problem)
    setup = doc.estimate_pages
    drawn = draw_estimate_pages(
        items,
        estimate_line=str(setup.get("memo", STANDARD_MEMO)).format(**tokens),
        estimate_no=tokens.get("estimate_no", ""),
        work=tokens.get("name_of_work", ""),
        closing=[str(line) for line in setup.get("closing", STANDARD_CLOSING)],
        watermark=watermark,
    )
    with_blank = _page_count(template.blank(doc.key))
    tokens["dtp_pages"] = f"{with_blank + drawn.pages:02d}"
    return drawn


def _page_count(data: bytes) -> int:
    return len(pdf_text(data))


def _from_pages(out: Generated, key: str, doc: DocumentDef) -> None:
    """A document that is some pages of another one already made (e.g. the notice = DTP p.4)."""
    source = str(doc.source["document"])  # type: ignore[index]
    pages = [int(p) for p in doc.source["pages"]]  # type: ignore[index]
    data = pick_pages(out.files[source], pages)
    out.files[key] = data
    placed = [
        {**i, "page": pages.index(i["page"]) + 1}
        for i in out.inserted[source]
        if i.get("page") in pages
    ]
    out.inserted[key] = placed
    text = _flat(" ".join(pdf_text(data)))
    missing = [p["text"] for p in placed if _flat(p["text"]) not in text]
    out.checks.append(
        {
            "document": key,
            "check": "values_present",
            "ok": not missing,
            "detail": f"Not found after writing: {missing}" if missing else None,
        }
    )
