"""Make the DTP, notice and BOQ for one set of confirmed values, then prove they agree.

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

from app.tender_docs.items import parse_items
from app.tender_docs.pdf_fill import FillError, fill_pdf, pdf_text
from app.tender_docs.schedule import Drawn, draw_estimate_pages, pick_pages, splice
from app.tender_docs.template import DocumentDef, TenderTemplate
from app.tender_docs.values import parse_amount, printable
from app.tender_docs.xls_fill import fill_xls, has_macros, read_cells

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
CONTENT_TYPES = {"pdf": "application/pdf", "xls": "application/vnd.ms-excel"}


@dataclass
class Generated:
    files: dict[str, bytes] = field(default_factory=dict)
    # per document: [{field, page | cell, text}] — what was written where (for the preview)
    inserted: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    checks: list[dict[str, Any]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.checks)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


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
