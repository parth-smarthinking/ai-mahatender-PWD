"""A typed page's own text is kept as its notes; the AI writes notes only for the rest
(plan step 2.1)."""

import io
from typing import Any

from pypdf import PdfReader, PdfWriter

from app.infrastructure.ai.llm import Text
from app.modules.evaluation.match import NotedPage, checked
from app.pipelines.find_parts import OWN_TEXT_CHARS, find_parts
from app.pipelines.pages import Page, read_pages
from tests.helpers import NIT_PDF, SCANNED_LICENCE
from tests.test_skip_pages import TYPES, Labeller, picture

PDF = "application/pdf"


def ocr_layer_on_a_scan() -> bytes:
    """A scanned page with a text layer over it, as a scanner's OCR makes."""
    writer = PdfWriter(clone_from=io.BytesIO(SCANNED_LICENCE.read_bytes()))
    writer.pages[0].merge_page(PdfReader(io.BytesIO(NIT_PDF.read_bytes())).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_only_typed_text_is_the_pages_own() -> None:
    typed = read_pages(NIT_PDF.read_bytes(), PDF, 1)[0]
    assert typed.text and typed.own_text
    scan = read_pages(SCANNED_LICENCE.read_bytes(), PDF, 1)[0]
    assert scan.text is None and not scan.own_text
    ocr = read_pages(ocr_layer_on_a_scan(), PDF, 1)[0]
    assert ocr.text and not ocr.own_text  # text over a page-sized picture: OCR, AI notes


async def test_typed_pages_keep_their_words_and_the_ai_notes_the_rest() -> None:
    llm = Labeller()
    words = "Certificate of annual turnover of Ganesh Power Works for FY 2024-25: Rs. 58,00,000"
    pages = [
        Page(1, words, None, own_text=True),
        Page(2, None, picture("A scanned work order")),
        Page(3, "x" * (OWN_TEXT_CHARS + 500), None, own_text=True),
    ]
    found = await find_parts(llm, pages, TYPES)
    notes = {n["page"]: n for n in found.notes}
    assert notes[1]["notes"] == words and notes[1]["from"] == "page text"
    assert notes[2]["notes"] == "PAN card page 2" and notes[2]["from"] == "AI"
    assert len(notes[3]["notes"]) == OWN_TEXT_CHARS
    assert notes[1]["readable"] and notes[3]["readable"]


async def test_the_question_is_the_same_in_every_call() -> None:
    sent: list[list[str]] = []

    class Recording(Labeller):
        async def complete_json(self, **kwargs):  # type: ignore[no-untyped-def]
            if kwargs["schema_name"] == "find_document_pages":  # not the boundary check (2.3)
                sent.append([c.text for c in kwargs["content"][:2] if isinstance(c, Text)])
            return await super().complete_json(**kwargs)

    pages = [Page(n, f"typed page {n} " * 10, None, own_text=n != 3) for n in range(1, 11)]
    await find_parts(Recording(), pages, TYPES)
    assert len(sent) == 2 and sent[0][0] == sent[1][0]  # cacheable start
    assert sent[0][1].startswith("Write notes for pages 3; leave notes empty for the others.")
    assert sent[1][1].startswith("Leave notes empty for every page below.")
    assert "say nothing about a page" in sent[1][1]  # empty notes are not a blank page


class Misreader(Labeller):
    """Writes notes with a misread figure: Rs. 85,00,000 where the page says 58,00,000."""

    async def complete_json(self, **kwargs: Any) -> Any:
        result = await super().complete_json(**kwargs)
        for row in result.data["pages"]:
            row["notes"] = "Turnover certificate, 2024-25 Rs. 85,00,000, signed by the CA"
        return result


async def test_proof_is_checked_against_the_real_words_of_a_typed_page() -> None:
    """Plan step 2.2: the AI misreads a figure and quotes its own wrong words as proof. On a
    typed page the notes are the page's text, so the wrong quote is not found: no pass.
    Before step 2.1 (and still for a scan, where the AI's notes are all there is) the wrong
    quote matched the AI's own notes and passed."""
    text = (
        "CERTIFICATE OF ANNUAL TURNOVER of Ganesh Power Works: 2023-24 Rs. 52,00,000, "
        "2024-25 Rs. 58,00,000, 2025-26 Rs. 64,00,000. CA S. R. Kale, UDIN 26100002"
    )

    async def proof(own_text: bool, words: str) -> str:
        found = await find_parts(Misreader(), [Page(1, text, None, own_text)], TYPES)
        pages = {
            f"F1-P{n['page']}": NotedPage(
                f"F1-P{n['page']}", "d", "f.pdf", n["page"], n["notes"], n["readable"]
            )
            for n in found.notes
        }
        row = {"key": "C3", "answer": "met", "reason": "", "pages": ["F1-P1"], "company": ""}
        return str(checked({**row, "words": words}, pages)["answer"])

    misread = "2024-25 Rs. 85,00,000"
    assert await proof(True, misread) == "doubtful"  # typed page: checked against its text
    assert await proof(True, "2024-25 Rs. 58,00,000") == "met"  # the real words pass
    assert await proof(False, misread) == "met"  # AI notes only: the misread passes
