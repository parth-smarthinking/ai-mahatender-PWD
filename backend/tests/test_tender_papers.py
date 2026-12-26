"""Upload tender: the officer adds unsorted papers (often one PDF with the notice inside the
DTP); the details are found in them, shown to the officer, and the tender is made from what
the officer sends back. The papers are made by the division templates, so every value is known."""

import io
from functools import lru_cache
from typing import Any

import httpx
import pytest
from pypdf import PdfReader, PdfWriter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai.llm import FakeLLM, get_llm
from app.main import app
from app.models import Document, Tender, UserRole
from app.modules.drafting.documents.generate import generate
from app.modules.drafting.documents.template import load_tender_template
from app.modules.tenders.paper_facts import (
    PaperFacts,
    PaperPage,
    likely_kinds,
    paper_kinds,
    read_paper_facts,
)
from app.pipelines.page_rows import page_rows
from app.pipelines.pages import page_texts
from tests.helpers import NIT_PDF, auth, make_department, make_user
from tests.test_real_tenders import CITY, HOSPITAL
from tests.test_tender_dhule import VALUES as DHULE
from tests.test_tender_divisions import OWN, values_for
from tests.test_tender_drafts import VALUES as MUMBAI

URL = "/api/v1/tenders"
NAME = DHULE["name_of_work"]
MONTHS = {"90 Days": 3, "6 Months": 6}
DIVISIONS = [*sorted(OWN), "dhule_b1_v1", "south_mumbai_b1_v1"]
NO_DATE = ("amravati_b1_v1", "chandrapur_b1_v1", "south_mumbai_b1_v1")  # not printed in the DTP


def values_of(key: str) -> dict[str, Any]:
    return {"dhule_b1_v1": DHULE, "south_mumbai_b1_v1": MUMBAI}.get(key) or values_for(key)


@lru_cache
def papers(key: str) -> dict[str, bytes]:
    template = load_tender_template(key)
    assert template is not None
    return generate(template, values_of(key)).files


def facts_of(data: bytes) -> PaperFacts:
    texts = page_texts(data, 1, 400)
    rows = page_rows(data, list(texts)[:15])
    return read_paper_facts([PaperPage("a.pdf", n, t, rows.get(n, "")) for n, t in texts.items()])


def of(text: str) -> PaperFacts:
    return read_paper_facts([PaperPage("a.pdf", 1, text)])


# --- reading ------------------------------------------------------------------------------


@pytest.mark.parametrize("key", DIVISIONS)
def test_one_pdf_with_notice_and_dtp_gives_every_detail(key: str) -> None:
    wanted = values_of(key)
    facts = facts_of(papers(key)["dtp"])
    found = facts.values
    assert found["reference_no"] == wanted["estimate_no"].replace(" /", "/")
    assert found["title"].casefold() == wanted["name_of_work"].casefold()
    assert found["estimated_cost"] == wanted["estimated_cost"]
    assert found["emd"] == wanted["emd"]
    months = wanted.get("completion_months") or MONTHS[wanted["completion_period"]]
    assert found["completion_months"] == int(months)
    assert found.get("bid_end") == (None if key in NO_DATE else wanted["bid_end"])
    assert not facts.several_works
    assert facts.places.keys() == facts.quotes.keys() == found.keys()


@pytest.mark.parametrize("key", DIVISIONS)
def test_what_a_file_contains(key: str) -> None:
    texts = list(page_texts(papers(key)["dtp"], 1, 400).values())
    # South Mumbai's notice is a file of its own; the other DTPs have it inside
    expected = ["dtp"] if key == "south_mumbai_b1_v1" else ["notice", "dtp"]
    assert paper_kinds("scan001.pdf", texts) == expected


def test_kinds_of_a_notice_alone_a_scan_and_excel() -> None:
    assert paper_kinds("x.pdf", list(page_texts(NIT_PDF.read_bytes(), 1, 9).values())) == ["notice"]
    assert paper_kinds("Tender Notice 31.pdf", ["", ""]) == ["notice"]  # a scan: by its name
    assert paper_kinds("notice and DTP.pdf", [""]) == ["notice", "dtp"]
    assert paper_kinds("scan001.pdf", [""]) == []
    # Neither the pages nor the name say it: the usual contents, which the officer can change
    assert (likely_kinds(2), likely_kinds(94)) == (["notice"], ["notice", "dtp"])


def test_other_offices_wording_and_the_page_it_is_on() -> None:
    facts = read_paper_facts([PaperPage("a.pdf", 1, CITY), PaperPage("a.pdf", 2, "")])
    found = facts.values
    assert (found["estimated_cost"], found["emd"], found["completion_months"]) == (
        "78288775",
        "391444",
        12,
    )
    assert found["title"] == "Development of Parking near the Bus Stand"
    facts = read_paper_facts([PaperPage("a.pdf", 4, "Cover"), PaperPage("a.pdf", 5, HOSPITAL)])
    found = facts.values
    assert (found["estimated_cost"], found["emd"], found["completion_months"]) == (
        "176454768",  # the total, not one of its parts
        "882500",
        12,
    )
    assert found["title"] == "Construction of 3 rd Floor on Existing Trauma Centre"
    assert {facts.places[name] for name in found} == {("a.pdf", 5)}


def test_figures_that_make_no_sense_are_left_empty() -> None:
    found = of("Estimated cost Rs. 38,37,310 Earnest money 1 % subject to minimum Rs. 25").values
    assert found["estimated_cost"] == "3837310" and "emd" not in found
    heading = "Name of Work, Estimated Cost, Earnest Money, Security Deposit are as under"
    assert of(heading).values == {}


def test_a_notice_for_several_works_is_flagged() -> None:
    row = "Est.No.{0}/2026-27: Providing lights at {1} {2}/- {3}/- {4}/- 90 Days "
    facts = of(row.format(11, "Nashik", "10,00,000", "10,000", "20,000")
               + row.format(12, "Dhule", "25,00,000", "25,000", "50,000"))  # fmt: skip
    assert facts.several_works
    assert facts.values["estimated_cost"] == "1000000" and facts.values["emd"] == "10000"


# --- the API ------------------------------------------------------------------------------


@pytest.fixture
async def officer(api: httpx.AsyncClient, db_session: AsyncSession) -> dict[str, str]:
    department = await make_department(db_session, "PWD_ELECTRICAL")
    await make_user(db_session, "officer@pwd.test", UserRole.TENDER_OFFICER, department)
    await make_user(db_session, "evaluator@pwd.test", UserRole.EVALUATOR, department)
    return await auth(api, "officer@pwd.test")


def pdf(name: str, data: bytes) -> tuple[str, tuple[str, io.BytesIO, str]]:
    return ("files", (name, io.BytesIO(data), "application/pdf"))


def dhule() -> tuple[str, tuple[str, io.BytesIO, str]]:
    return pdf("2185.pdf", papers("dhule_b1_v1")["dtp"])


async def documents(session: AsyncSession) -> dict[str, str | None]:
    return {d.original_filename: d.doc_type for d in await session.scalars(select(Document))}


async def test_read_papers_shows_values_with_their_page_and_saves_nothing(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession
) -> None:
    answer = await api.post(f"{URL}/read-papers", files=[dhule(), dhule()], headers=officer)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert [f["position"] for f in body["files"]] == [0]  # the same file twice
    assert body["files"][0]["kinds"] == ["notice", "dtp"]
    cost = body["values"]["estimated_cost"]
    assert (cost["value"], cost["file"], cost["page"]) == ("1396044", "2185.pdf", 4)
    assert "1396044" in cost["quote"]
    assert body["values"]["bid_end"]["value"] == "2026-12-12T15:00"
    assert body["duplicate"] is None and not body["several_works"]
    assert (await db_session.scalars(select(Tender))).all() == []


async def test_upload_uses_what_the_officer_sent_and_stores_a_combined_pdf_once(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession
) -> None:
    sent = {"kinds": "notice,dtp", "reviewed": "true", "reference_no": "3104/2026-27",
            "title": "Street lights, corrected", "estimated_cost": "14,00,000"}  # fmt: skip
    made = await api.post(f"{URL}/upload", files=[dhule()], data=sent, headers=officer)
    assert made.status_code == 201, made.text
    tender = made.json()
    assert tender["title"] == "Street lights, corrected"
    assert tender["estimated_cost"] == "1400000.00"
    # Cleared by the officer: not filled in again behind their back
    assert tender["emd_amount"] is None and tender["bid_submission_end"] is None
    made_from = await db_session.scalar(select(Tender))
    assert made_from is not None
    # The unchanged reference is not theirs; what they changed or cleared is
    assert made_from.details["typed_by_officer"] == {
        "title": "Street lights, corrected",
        "estimated_cost": "1400000",
        "emd": "",
        "bid_end": "",
        "completion_months": "",
    }
    assert await documents(db_session) == {"2185.pdf": "nit"}

    again = await api.post(f"{URL}/read-papers", files=[dhule()], headers=officer)
    assert again.json()["duplicate"]["tender_id"] == tender["id"]


async def test_the_same_file_under_another_reference_is_noticed_but_not_refused(
    api: httpx.AsyncClient, officer: dict[str, str]
) -> None:
    sent = {"reviewed": "true", "reference_no": "OTHER/1", "estimated_cost": "1396044",
            "bid_submission_end": "2026-12-12T15:00:00+05:30"}  # fmt: skip
    made = await api.post(f"{URL}/upload", files=[dhule()], data=sent, headers=officer)
    assert made.status_code == 201, made.text
    again = (await api.post(f"{URL}/read-papers", files=[dhule()], headers=officer)).json()
    assert again["duplicate"] is None
    assert again["same_files"] == {"reference_no": "OTHER/1", "tender_id": made.json()["id"]}


async def test_the_ai_is_asked_only_for_what_is_missing(
    api: httpx.AsyncClient, officer: dict[str, str]
) -> None:
    full = FakeLLM(answers={})
    app.dependency_overrides[get_llm] = lambda: full
    assert (await api.post(f"{URL}/read-papers", files=[dhule()], headers=officer)).is_success
    assert full.calls == []  # nothing was missing: no question, no cost


async def test_upload_without_review_reads_the_details_itself(
    api: httpx.AsyncClient, officer: dict[str, str], db_session: AsyncSession
) -> None:
    files = [dhule(), pdf("notice.pdf", papers("dhule_b1_v1")["notice"]),
             ("files", ("boq.xls", io.BytesIO(papers("dhule_b1_v1")["boq"]), "x/y"))]  # fmt: skip
    made = await api.post(f"{URL}/upload", files=files, headers=officer)
    assert made.status_code == 201, made.text
    assert (made.json()["title"], made.json()["emd_amount"]) == (NAME, "14000.00")
    # The notice also came alone, so the big PDF is the DTP
    assert await documents(db_session) == {
        "2185.pdf": "dtp", "notice.pdf": "nit", "boq.xls": "boq",
    }  # fmt: skip


async def test_scanned_notice_joined_to_a_dtp(
    api: httpx.AsyncClient, officer: dict[str, str]
) -> None:
    both = PdfWriter()
    for part in ("notice", "dtp"):
        both.append(PdfReader(io.BytesIO(papers("south_mumbai_b1_v1")[part])))
    out = io.BytesIO()
    both.write(out)
    answer = await api.post(
        f"{URL}/read-papers", files=[pdf("all.pdf", out.getvalue())], headers=officer
    )
    body = answer.json()
    assert body["values"]["estimated_cost"]["value"] == MUMBAI["estimated_cost"]
    assert body["values"]["emd"]["value"] == MUMBAI["emd"]
    assert body["files"][0]["scanned_pages"] > 0


async def test_bad_papers_are_refused(api: httpx.AsyncClient, officer: dict[str, str]) -> None:
    blank = PdfWriter()
    blank.add_blank_page(200, 200)
    out = io.BytesIO()
    blank.write(out)
    scan = [pdf("scan001.pdf", out.getvalue())]
    cost = {"estimated_cost": "500000"}

    async def upload(files: Any, data: dict[str, str]) -> httpx.Response:
        return await api.post(f"{URL}/upload", files=files, data=data, headers=officer)

    unsaid = await upload(scan, {**cost, "kinds": ""})
    assert "say what this file contains" in unsaid.json()["detail"]
    missing = await upload([pdf("s.pdf", out.getvalue())], {"kinds": "notice", "reviewed": "true"})
    assert missing.json()["detail"]["code"] == "no_cost"
    assert (
        await upload([pdf("s.pdf", out.getvalue())], {**cost, "kinds": "rates"})
    ).status_code == 422
    picture = [("files", ("a.png", io.BytesIO(b"\x89PNG\r\n\x1a\n0000"), "image/png"))]
    assert (await upload(picture, cost)).status_code == 422
    broken = await api.post(
        f"{URL}/read-papers", files=[pdf("dtp.pdf", b"%PDF-1.4 broken")], headers=officer
    )
    assert broken.status_code == 200
    assert broken.json()["files"][0]["readable"] is False
    assert broken.json()["files"][0]["kinds"] == ["dtp"]  # its name says so
    nameless = await api.post(f"{URL}/read-papers", files=scan, headers=officer)
    guess = nameless.json()["files"][0]
    assert (guess["kinds"], guess["kinds_found"]) == (["notice"], False)
    evaluator = await auth(api, "evaluator@pwd.test")
    assert (
        await api.post(f"{URL}/read-papers", files=[dhule()], headers=evaluator)
    ).status_code == 403
