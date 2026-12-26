"""The AI reads the tender papers; code checks its answer; clear requirements are ticked."""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.infrastructure.ai.llm import FakeLLM, bidder_ai_allowed, get_bidder_llm
from app.infrastructure.storage.s3 import Storage
from app.models import Document, Job, JobStatus
from app.pipelines.pages import Page, is_garbled, read_pages
from app.pipelines.tender_requirements import PARAMS, Source, locate, read_requirements
from app.workers.runner import SessionFactory, run_job
from tests.conftest import AIBox, RecordingQueue
from tests.helpers import NIT_PDF
from tests.test_officer_flow import Flow, officer_flow

PAGE_1 = "Earnest money of Rs. 17,000/- shall be paid online. Registration is not necessary."
PAGE_2 = (
    "Electrical Contractor Registration Certificate in Class B and Above.\n"
    "One similar type of work amounting to 30% value of the estimated cost during Last 5 Years.\n"
    "Maximum annual turnover must be at least 80% of the estimated cost.\n"
    "Affidavit on Rs 100 stamp paper for technical documents."
)
PAGES = [Page(1, text=PAGE_1), Page(2, text=PAGE_2)]


def item(kind: str, quote: str, page: int = 2, **params: Any) -> dict[str, Any]:
    document_type = params.pop("document_type", None)
    conditional = params.pop("conditional", False)
    when = params.pop("when", "with_technical_bid")
    return {
        "kind": kind,
        "title": params.pop("title", quote),
        "quote": quote,
        "page": page,
        "when": when,
        "document_type": document_type,
        "conditional": conditional,
        "params": {**dict.fromkeys(PARAMS), **params},
    }


def fake(
    *items: dict[str, Any], denied: list[tuple[str, int]] | None = None, **grouping: Any
) -> FakeLLM:
    denials = [{"statement": text, "page": page} for text, page in denied or []]
    answer = {"groups": [], "not_bidder_checks": [], "conflicts": [], **grouping}
    return FakeLLM(
        answers={
            "read_tender_requirements": {"requirements": list(items), "not_required": denials},
            "group_tender_requirements": answer,
        }
    )


async def reading(llm: FakeLLM, pages: list[Page] = PAGES) -> Any:
    return await read_requirements(llm, [Source("d", "dtp.pdf", pages)])


def test_a_quote_must_be_on_a_page() -> None:
    assert locate("earnest money  of rs 17,000", 1, PAGES) == (1, True)
    assert locate("Maximum annual turnover must", 1, PAGES) == (2, True)  # wrong page: corrected
    assert locate("not necessary. Electrical Contractor Registration", 1, PAGES) == (1, True)
    assert locate("Bidders must own a helicopter", 1, PAGES) is None
    assert locate("a b", 1, PAGES) is None
    assert locate("words on a picture", 3, [*PAGES, Page(3, png=b"x")]) == (3, False)


async def test_an_invented_quote_or_figure_is_not_used() -> None:
    emd = "Earnest money of Rs. 17,000/- shall be paid"
    result = await reading(
        fake(
            item("earnest_money", emd, 1, required_amount=99000, exemption_allowed="yes"),
            item("other", "Bidders must own a helicopter", title="Own a helicopter"),
        )
    )
    (only,) = result.suggestions
    assert only["params"] == {}  # 99000 is not on the page; an exemption is never assumed
    assert [s["title"] for s in result.set_aside] == ["Own a helicopter"]


async def test_the_figures_go_to_the_right_check() -> None:
    result = await reading(
        fake(
            item("earnest_money", "Earnest money of Rs. 17,000/-", 1, required_amount=17000),
            item("pwd_registration", "Certificate in Class B and Above", required_class="Class B"),
            item(
                "verified_experience",
                "One similar type of work amounting to 30% value",
                one_work_percent=30,
                similar_work_lookback_years=5,
                required_amount=17000,  # not a figure of this check
            ),
            item(
                "average_turnover",
                "Maximum annual turnover must be at least 80%",
                percent_of_estimated_cost=80,
            ),
            item("bid_capacity", "Affidavit on Rs 100 stamp paper", M=2),  # no such figure here
        )
    )
    by_kind: dict[str, list[dict[str, Any]]] = {}
    for s in result.suggestions:
        by_kind.setdefault(s["kind"], []).append(s)
    assert by_kind["earnest_money"][0]["params"] == {"required_amount": 17000}
    assert by_kind["pwd_registration"][0]["params"] == {"required_class": "B"}
    assert by_kind["verified_experience"][0]["params"] == {
        "one_work_percent": 30,
        "similar_work_lookback_years": 5,
    }
    assert "average_turnover" not in by_kind and "bid_capacity" not in by_kind
    assert len(by_kind["other"]) == 2


async def test_repeats_are_grouped_and_contradictions_reported() -> None:
    papers = "for technical documents"
    result = await reading(
        fake(
            item("other", papers, document_type="document_affidavit", title="Affidavit"),
            item("other", "stamp paper for technical", when="blank_form", title="Form"),
            item("other", "Registration is not necessary", 1),
            item("pwd_registration", "Class B and Above", required_class="B"),
            item("pwd_registration", "Certificate in Class B", required_class="A"),
            groups=[[0, 1, 3], [2], [99, 2]],  # 99 does not exist; 4 is left out
            not_bidder_checks=[2, 3],  # 3 has a check of its own: kept
            conflicts=["Page 1 says no registration is needed, page 2 asks for Class B."],
        )
    )
    assert [s["kind"] for s in result.suggestions] == ["pwd_registration", "other"]
    registration, other = result.suggestions
    assert len(registration["also"]) == 1 and len(other["also"]) == 1
    assert other["document_type"] == "document_affidavit"
    assert len(result.conflicts) == 2 and "required class" in result.conflicts[1]
    assert [s["reason"] for s in result.set_aside] == ["not_a_check"]


async def test_what_must_not_pass_by_itself() -> None:
    result = await reading(
        fake(
            # A condition: the file being there is not enough
            item("other", "Maximum annual turnover must be", document_type="works_in_hand"),
            item("other", "Affidavit on Rs 100 stamp paper", document_type="document_affidavit"),
            item("other", "for technical documents", when="after_award", title="Drawings"),
            # In the same group as a check, but its own requirement
            item("pwd_registration", "Class B and Above", required_class="B"),
            item("other", "value of the estimated cost", title="Contractor's declaration"),
            groups=[[0], [1], [2, 3]],
        )
    )
    assert [s["kind"] for s in result.suggestions] == ["pwd_registration", *["other"] * 3]
    assert all(s["document_type"] is None for s in result.suggestions)
    assert [(s["title"], s["reason"]) for s in result.set_aside] == [("Drawings", "later")]


async def test_the_kind_must_fit_and_forms_are_left_out() -> None:
    result = await reading(
        fake(
            item("supervisor_certificate", "for technical documents", title="Technical personnel"),
            item("other", "stamp paper for technical", when="blank_form", title="Form"),
        )
    )
    assert [(s["kind"], s["title"]) for s in result.suggestions] == [
        ("other", "Technical personnel")
    ]
    assert [(s["title"], s["reason"]) for s in result.set_aside] == [("Form", "form")]


async def test_an_exemption_that_is_not_accepted_is_taken_over() -> None:
    refusal = "Exemption certificate shall not be accepted in lieu of Earnest Money"
    pages = [*PAGES, Page(3, text=refusal)]
    emd = item("earnest_money", "Earnest money of Rs. 17,000/-", 1, required_amount=17000)
    denied = [(refusal, 3), ("Exemption from earnest money is not needed on Mondays", 3)]
    result = await reading(fake(emd, denied=denied), pages)
    (only,) = result.suggestions
    assert only["params"] == {"required_amount": 17000, "exemption_allowed": "no"}
    assert [place["page"] for place in only["also"]] == [3]
    assert [d["page"] for d in result.not_required] == [3]  # the invented one is not shown


async def test_papers_are_matched_by_the_tenders_own_words() -> None:
    result = await reading(
        fake(
            item("other", "for technical documents", document_type="document_affidavit"),
            item(
                "other",
                "stamp paper for technical documents",
                title="Affidavit",
                document_type="document_affidavit",
            ),
            item(
                "other",
                "Registration is not necessary",
                1,
                title="Second affidavit",
                document_type="document_affidavit",
            ),
            item(
                "verified_experience",
                "One similar type of work",
                similar_work_definition="similar type of work",
            ),
        )
    )
    kinds = [(s["title"], s["document_type"]) for s in result.suggestions if s["kind"] == "other"]
    assert kinds == [
        ("Second affidavit", None),
        ("for technical documents", None),
        ("Affidavit", "document_affidavit"),
    ]
    assert result.suggestions[0]["params"] == {}  # a phrase is not a definition


async def test_a_part_that_fails_is_reported_not_hidden() -> None:
    llm = fake(item("other", "Affidavit on Rs 100 stamp paper"))
    del llm.answers["group_tender_requirements"]  # grouping fails: suggestions still come
    assert len((await reading(llm)).suggestions) == 1

    class Flaky(FakeLLM):
        async def complete_json(self, **call: Any) -> Any:
            if call["schema_name"] == "read_tender_requirements" and len(self.calls) == 1:
                self.calls.append(call)
                raise TimeoutError("slow")
            return await super().complete_json(**call)

    flaky = Flaky(answers=fake(item("other", "Affidavit on Rs 100 stamp paper")).answers)
    many = [*PAGES, *(Page(n, text="Nothing is asked for here.") for n in range(3, 18))]
    result = await reading(flaky, many)
    assert result.unread == ["dtp.pdf 8-16"]
    with pytest.raises(Exception, match="no answer"):
        await reading(FakeLLM())


def test_broken_marathi_text_is_also_sent_as_a_picture() -> None:
    assert is_garbled("\u00ba\u00c9\u00c7 {\u00c9j\u00c9 " * 20)
    assert not is_garbled("सर्व पात्र निविदाकारांनी " * 10 + "Rs. 17,000/- 40 °C")
    plain = read_pages(NIT_PDF.read_bytes(), "application/pdf", 9, show_garbled=True)
    assert all(page.png is None for page in plain)


def test_bidder_files_need_their_own_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings.model_fields["ai_bidder_documents"].default is False
    monkeypatch.setattr(get_settings(), "ai_provider", "fake")
    monkeypatch.setattr(get_settings(), "ai_bidder_documents", False)
    assert not bidder_ai_allowed() and get_bidder_llm() is None
    monkeypatch.setattr(get_settings(), "ai_bidder_documents", True)
    assert get_bidder_llm() is not None


async def test_a_bidder_file_is_never_sent_when_the_switch_is_off(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(get_settings(), "ai_bidder_documents", False)
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    document = await flow.upload("emd_receipt", inspect=False)
    llm = FakeLLM()
    for kind in ("document.inspect", "document.extract"):
        job = Job(kind=kind, payload={"document_id": document["id"]})
        db_session.add(job)
        await db_session.commit()
        assert await flow.run(str(job.id), llm) is JobStatus.SUCCEEDED
    assert llm.calls == []
    row = await db_session.get(Document, uuid.UUID(document["id"]))
    assert row is not None and row.extracted in (None, {})


async def upload_dtp(flow: Flow) -> None:
    uploaded = await flow.api.post(
        f"{flow.tender}/documents",
        headers=flow.headers,
        data={"doc_type": "dtp"},
        files={"file": ("dtp.pdf", NIT_PDF.read_bytes(), "application/pdf")},
    )
    job_id = uploaded.raise_for_status().json()["job_id"]
    llm = FakeLLM()
    assert await flow.run(job_id, llm) is JobStatus.SUCCEEDED
    assert llm.calls == []  # tender papers are read only when the officer asks


async def test_read_pick_confirm(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, evaluator = await officer_flow(api, db_session, session_factory, test_storage)
    read, add = f"{flow.tender}/requirements/read", f"{flow.tender}/requirements/add"
    assert (await flow.call("POST", read)).status_code == 409  # AI off
    first = read_pages(NIT_PDF.read_bytes(), "application/pdf", 1)[0]
    quote = " ".join((first.text or "").split()[:8])
    ai.client = fake(
        item("earnest_money", quote, 1),
        item("other", quote, 1, title="Affidavit", document_type="document_affidavit"),
        item("other", quote, 1, title="Repeat", document_type="works_in_hand"),
        groups=[[0], [1], [2]],
    )
    assert (await flow.call("POST", read)).status_code == 409  # no DTP yet
    await upload_dtp(flow)
    assert (await flow.call("POST", read, headers=evaluator)).status_code == 403

    before = await flow.ok("POST", f"{flow.tender}/criteria/prepare")
    started = await flow.ok("POST", read)
    assert started["running"] is True
    again = await flow.ok("POST", read)
    assert again["job_id"] == started["job_id"]
    assert queue.job_ids.count(uuid.UUID(started["job_id"])) == 1

    done = await run_job(
        uuid.UUID(started["job_id"]), session_factory, test_storage, queue, ai.client
    )
    assert done is JobStatus.SUCCEEDED
    page = await flow.ok("GET", f"{flow.tender}/requirements")
    # The overlapping entry with the same quote counts once.
    assert [s["kind"] for s in page["suggestions"]] == ["earnest_money", "other"]
    # The checklist was open already: both are clear, so the system ticked them.
    assert page["ticked"] and all(s["added"] for s in page["suggestions"])
    assert len(await flow.ok("GET", f"{flow.tender}/criteria")) == len(before) + 1

    pick = {"job_id": started["job_id"], "keys": ["s1", "s2"]}
    assert (await flow.call("POST", add, pick, evaluator)).status_code == 403
    assert (await flow.call("POST", add, {**pick, "keys": ["s9"]})).status_code == 422
    draft = await flow.ok("POST", add, pick)
    assert len(draft) == len(before) + 1
    emd = next(c for c in draft if c["code"] == "EMD")
    assert emd["params"]["exemption_allowed"] is None  # the officer still has to choose
    assert emd["params"]["required_amount"] == 134600  # kept from the tender record
    assert emd["nit_evidence"]["page"] == 1 and emd["clause"]["page"] == 1
    added = draft[-1]
    assert added["check"] == "required_documents" and added["code"] == "R1"
    assert added["evidence_doc_types"] == ["document_affidavit"]
    assert len(await flow.ok("POST", add, pick)) == len(draft)  # twice changes nothing
    page = await flow.ok("GET", f"{flow.tender}/requirements")
    assert all(s["added"] for s in page["suggestions"])

    # A new tender file makes the suggestions out of date.
    await upload_second(flow)
    assert (await flow.ok("GET", f"{flow.tender}/requirements"))["current"] is False
    assert (await flow.call("POST", add, pick)).status_code == 409


async def upload_second(flow: Flow) -> None:
    changed = NIT_PDF.read_bytes() + b"\n%second version\n"
    uploaded = await flow.api.post(
        f"{flow.tender}/documents",
        headers=flow.headers,
        data={"doc_type": "corrigendum"},
        files={"file": ("corrigendum.pdf", changed, "application/pdf")},
    )
    uploaded.raise_for_status()


async def test_the_tenders_own_routes_replace_the_standard_ones(
    api: httpx.AsyncClient,
    db_session: AsyncSession,
    session_factory: SessionFactory,
    test_storage: Storage,
    queue: RecordingQueue,
    ai: AIBox,
) -> None:
    flow, _ = await officer_flow(api, db_session, session_factory, test_storage)
    await upload_dtp(flow)
    pages = read_pages(NIT_PDF.read_bytes(), "application/pdf", 9)
    number = next(p for p in pages if "40%" in (p.text or ""))
    text = number.text or ""
    quote = " ".join(text[text.index("40%") - 30 :].split()[:9])
    ai.client = fake(item("verified_experience", quote, number.number, one_work_percent=40))
    started = await flow.ok("POST", f"{flow.tender}/requirements/read")
    await run_job(uuid.UUID(started["job_id"]), session_factory, test_storage, queue, ai.client)
    draft = await flow.ok(
        "POST", f"{flow.tender}/requirements/add", {"job_id": started["job_id"], "keys": ["s1"]}
    )
    assert [c["code"] for c in draft] == ["LICENCE", "REG", "FEE", "EMD", "WORK"]
    work = next(c for c in draft if c["code"] == "WORK")
    assert work["params"]["one_work_percent"] == 40
    assert work["params"]["two_works_percent"] is None
    assert work["params"]["similar_work_lookback_years"] is None
    assert work["params"]["similar_work_definition"]  # still the standard one, so flagged
    assert work["needs_verification"] is True
    assert work["nit_evidence"]["from_template"] == ["similar_work_definition"]
