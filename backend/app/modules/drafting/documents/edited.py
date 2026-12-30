"""A DTP or notice that an officer changed in the Word editor: its PDF, its checks, and what is
different from the document as it was made.

The officer decides about the changes, so nothing found here stops them: it is listed as a
warning, and they confirm the list when they approve.
"""

import difflib
import io
import re
from dataclasses import dataclass
from typing import Any

import docx
from docx.oxml.ns import qn

from app.modules.drafting.documents import checks
from app.modules.drafting.documents.assemble import Printed
from app.modules.drafting.documents.checks import SHARED, squash
from app.modules.drafting.documents.docx_build import add_watermark
from app.modules.drafting.documents.markup import PAGE_OF, PAGES, blanks
from app.modules.drafting.documents.pdf_export import to_pdf
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import TenderTemplate
from app.modules.drafting.documents.values import setup_tokens

MOST = 200  # changes listed; more is another document
LONGEST = 600  # characters shown of one paragraph
_DRAWN = {
    qn("w:drawing"), qn("w:pict"),
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent",
}  # fmt: skip


@dataclass(frozen=True)
class Edited:
    """What came of one document."""

    pdf: bytes  # with the watermark
    changes: list[dict[str, Any]]
    checks: list[dict[str, Any]]


def watermarked(data: bytes, text: str) -> bytes:
    doc = docx.Document(io.BytesIO(data))
    add_watermark(doc, text)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def paragraphs(data: bytes) -> list[str]:
    """The text of every paragraph, also in tables. Without page numbers and other fields, which
    change by themselves, and drawings."""
    body = docx.Document(io.BytesIO(data)).element.body
    out = []
    for paragraph in body.iter(qn("w:p")):
        if any(a.tag in _DRAWN for a in paragraph.iterancestors()):
            continue
        text, in_field = [], False
        for part in paragraph.iter():
            if part.tag == qn("w:fldChar"):
                in_field = part.get(qn("w:fldCharType")) in ("begin", "separate")
            elif in_field or any(a.tag in _DRAWN for a in part.iterancestors()):
                continue
            elif part.tag == qn("w:t"):
                text.append(part.text or "")
            elif part.tag in (qn("w:tab"), qn("w:br")) and part.getparent().tag == qn("w:r"):
                text.append(" ")
        if line := " ".join("".join(text).split()):
            out.append(line)
    return out


def changes(
    document: str, before: bytes, after: bytes, clauses: list[Printed], tokens: dict[str, str]
) -> list[dict[str, Any]]:
    """[{document, before, after, locked, values}]: each changed, new or removed paragraph.
    `locked`: standard legal text; `values`: facts of the tender that are no longer there."""
    old, new = paragraphs(before), paragraphs(after)
    legal = {squash(p) for c in clauses if c.locked for p in checks.pieces(c, tokens)}
    # Not a part of a longer number: 5118 is not in 511800
    facts = {n: re.compile(rf"(?<!\d){re.escape(squash(tokens[n]))}(?!\d)")
             for n in SHARED if len(tokens.get(n, "")) > 2}  # fmt: skip
    out: list[dict[str, Any]] = []
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for kind, a, b, c, d in matcher.get_opcodes():
        if kind == "equal":
            continue
        for number in range(max(b - a, d - c)):
            was = old[a + number] if a + number < b else ""
            now = new[c + number] if c + number < d else ""
            if squash(was) == squash(now):
                continue
            bare, still = squash(was), squash(now)
            out.append({
                "document": document, "before": was[:LONGEST], "after": now[:LONGEST],
                "locked": bool(was) and any(bare in text or text in bare for text in legal),
                "values": [
                    n for n, fact in facts.items() if fact.search(bare) and not fact.search(still)
                ],
            })  # fmt: skip
    return out[:MOST]


def read_edited(
    template: TenderTemplate, values: dict[str, Any], clauses: list[Printed],
    document: str, before: bytes, after: bytes, watermark: str,
) -> Edited:  # fmt: skip
    """The document as a PDF, with its checks and what was changed. A failed check of a changed
    document is a warning; an unchanged one must pass, as always."""
    setup = template.setup
    assert setup is not None
    pdf = to_pdf(watermarked(after, watermark))
    text = [c for c in clauses if document == "dtp" or c.section == "notice"]
    tokens = setup_tokens(setup, values)
    pages = {n: "" for c in text for n in blanks(c.text) if n == PAGES or n.startswith(PAGE_OF)}
    found = changes(document, before, after, text, {**tokens, **pages})
    fixed = [c for c in text if not any(n in pages for n in blanks(c.text))]
    read = checks.Read.of(document, pdf_text(pdf), setup, after)
    results = [
        *checks.text_checks(read, fixed, tokens, []),
        *checks.foreign_words(read, values, setup),
        checks.page_check(read),
        _references(read),
    ]
    return Edited(pdf, found, [_warning(r) for r in results] if found else results)


def _references(read: checks.Read) -> dict[str, Any]:
    """A section was removed, but the index or a clause still gives its page."""
    page = read.page_of("Reference source not found")
    detail = "A page number has nothing to point to any more: its section was removed"
    return checks.result(read.name, "page_numbers", page is None, detail if page else None,
                         page=page)  # fmt: skip


def _warning(result: dict[str, Any]) -> dict[str, Any]:
    return result if result["ok"] else {**result, "ok": True, "level": "warning"}
