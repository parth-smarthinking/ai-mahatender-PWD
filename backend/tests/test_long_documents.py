"""Plan step 2.4: a document longer than the pages read per document (AI_MAX_PAGES) is no
longer cut after its first pages. Its first and last pages are read, and the pages that best
match what its type needs (by the file's page notes, or the text layer)."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.criteria.doc_types import load_document_types
from app.infrastructure.ai.llm import FakeLLM
from app.infrastructure.storage.s3 import Storage
from app.models import Document, JobStatus
from app.pipelines.pages import choose_pages, page_texts, read_pages
from app.workers.runner import SessionFactory
from tests.conftest import AIBox, RecordingQueue
from tests.test_document_parts import merged_pdf, part, upload
from tests.test_officer_flow import officer_flow

WORDS = ["turnover", "financial year", "udin"]


def test_a_short_document_is_read_whole() -> None:
    texts = {n: "" for n in range(3, 8)}
    assert choose_pages(texts, WORDS, 8) == [3, 4, 5, 6, 7]


def test_a_long_document_keeps_its_ends_and_the_pages_with_its_facts() -> None:
    texts = {n: f"Note {n}: inventories and depreciation" for n in range(1, 13)}
    texts[11] = "Annexure A  Financial   year 2024-25 turnover Rs. 5,40,00,000"
    texts[6] = "UDIN 26045678ABCDE1234"
    texts[9] = "The turnover was audited"
    assert choose_pages(texts, WORDS, 5) == [1, 6, 9, 11, 12]  # 11 first: two words
    assert choose_pages(texts, WORDS, 3) == [1, 11, 12]
    assert choose_pages(texts, [], 4) == [1, 2, 3, 12]  # nothing to go by: from the start
    assert choose_pages(texts, WORDS, 1) == [1]


def test_whole_words_only() -> None:
    texts = {n: "" for n in range(1, 6)}
    texts[3] = "returnovers"  # not the word "turnover"
    texts[4] = "turnover"
    assert choose_pages(texts, WORDS, 3) == [1, 4, 5]


def test_the_words_of_a_type() -> None:
    words = load_document_types()["turnover_ca_certificate"].wanted_words()
    assert {"turnover", "udin", "financial year", "receipts"} <= set(words)
    assert not {"name", "date", "by", "fy"} & set(words)  # on every page, or too short
    assert len(words) == len(set(words))


def test_only_the_chosen_pages_are_read() -> None:
    data = merged_pdf(6)
    pages = read_pages(data, "application/pdf", 8, only={2, 5})
    assert [p.number for p in pages] == [2, 5]
    within = read_pages(data, "application/pdf", 8, first=3, last=5, only={2, 5, 6})
    assert [p.number for p in within] == [5]
    assert sorted(page_texts(data, 2, 4)) == [2, 3, 4]


async def test_a_long_part_is_read_where_its_facts_are(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ai_max_pages", 4)
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    ai.client = llm = FakeLLM()
    url = await upload(flow, 12, llm)
    file = await db_session.get(Document, uuid.UUID(url.rsplit("/", 1)[1]))
    assert file is not None
    # The file's page notes (as find_parts keeps them): the figures are on pages 8 and 9.
    notes = [{"page": n, "notes": f"Note {n} to the accounts"} for n in range(1, 13)]
    notes[7]["notes"] = "Annexure A: turnover by financial year"
    notes[8]["notes"] = "UDIN 26045678ABCDE1234 and the turnover total"
    file.page_notes = {"sha256": file.sha256, "pages": notes}
    await db_session.commit()

    kind = load_document_types()["turnover_ca_certificate"]
    empty = {"value": None, "page": None, "quote": None, "confidence": 0}
    fields: dict[str, dict[str, Any]] = {f.name: dict(empty) for f in kind.fields}
    fields["udin"] = {"value": "26045678ABCDE1234", "page": 8, "quote": "UDIN", "confidence": 1}
    fields["firm_name"] = {"value": "S. R. Kale", "page": 3, "quote": "Kale", "confidence": 1}
    llm.answers = {"extract_turnover_ca_certificate": {"fields": fields, "issues": []}}
    rows = [part("turnover_ca_certificate", 2, 11)]  # 10 pages, 4 are read
    saved = await flow.ok("PUT", f"{url}/parts", {"parts": rows})
    assert await flow.run(str(queue.job_ids[-1]), llm) is JobStatus.SUCCEEDED

    row = await db_session.get(Document, uuid.UUID(saved[0]["id"]))
    assert row is not None
    await db_session.refresh(row)
    assert [p["number"] for p in row.extracted["pages"]] == [2, 8, 9, 11]  # ends + the figures
    sent = str(llm.calls[-1]["content"])
    assert "Page 7 (" in sent and "Page 2 (" not in sent  # page 8 of the file is its page 7
    assert row.extracted["fields"]["udin"]["page"] == 9  # its page 8 = page 9 of the file
    assert row.extracted["fields"]["firm_name"]["page"] is None  # its page 3 was not read
