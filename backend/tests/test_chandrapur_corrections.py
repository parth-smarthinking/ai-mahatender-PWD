"""Corrections asked for by Chandrapur: the pre-tender conference, the class of contractor in the
list of papers, key values in bold, and the form's values in yellow in drafts only."""

import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import docx
import pytest
from docx.enum.text import WD_COLOR_INDEX

from app.modules.clauses.importing import read_master
from app.modules.drafting.documents.assemble import Printed, pick
from app.modules.drafting.documents.docx_build import _limits_bold
from app.modules.drafting.documents.generate import Generated, produce
from app.modules.drafting.documents.markup import Run, parse
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import TenderTemplate, compose
from app.modules.drafting.documents.values import asked, check_values
from app.modules.drafting.drafts import new_fields, with_rules
from tests.test_word_documents import item, needs_office

MASTER = Path(__file__).parents[2] / "domain/tender_templates/chandrapur/clauses_A.txt"
HELD = "05.01.2027 at 11.00 Hours, Office of the Executive Engineer, Chandrapur"
REGISTRATION = (
    "Electrical contractor registered in Class-‘B’ & above with Public Works "  # noqa: RUF001
    "Department, Government of Maharashtra."
)
FACTS = {
    "notice_no": "44", "financial_year": "2026-27", "estimate_no": "501/CND/2026-27",
    "name_of_work": "Providing EI in office building, Chandrapur.", "class_of_contractor": "B",
    "bid_start": "2027-01-01T12:00", "bid_end": "2027-01-12T18:00",
    "opening_at": "2027-01-14T12:00", "items": {"ei": [item(1525, 700)]},
}  # fmt: skip


def draft(**more: Any) -> tuple[TenderTemplate, dict[str, Any]]:
    template = compose("chandrapur", "A", "chandrapur", ["ei"])
    assert template is not None
    given = {k: {"value": v, "source": "officer"} for k, v in {**FACTS, **more}.items()}
    fields = with_rules(new_fields(template) | given, template)
    return template, {k: e["value"] for k, e in fields.items()}


def made(watermark: str | None, **more: Any) -> Generated:
    template, values = draft(**more)
    assert template.setup is not None
    rows: list[Any] = [
        SimpleNamespace(section=c.section, sort_order=c.sort_order, clause=c,
                        match_all=c.flags["match_all"], work_types=c.labels)
        for c in read_master(MASTER)
    ]  # fmt: skip
    clauses = [
        Printed(str(n), r.section, r.clause.title, r.clause.text, r.clause.flags["locked"],
                tuple(r.work_types))
        for n, r in enumerate(pick(rows, template.setup))
    ]  # fmt: skip
    return produce(template, values, watermark, clauses)


def runs(data: bytes) -> list[Any]:
    document = docx.Document(io.BytesIO(data))
    cells = [c for t in document.tables for row in t.rows for c in row.cells]
    paragraphs = [*document.paragraphs, *(p for c in cells for p in c.paragraphs)]
    return [r for p in paragraphs for r in p.runs]


def test_a_value_is_a_run_of_its_own_with_what_belongs_to_it() -> None:
    block = next(parse("Pay Rs. {emd}/- within {validity_days} days.",
                       {"emd": "22,000", "validity_days": "60"}))  # fmt: skip
    assert block.runs == [
        Run("Pay "), Run("Rs. 22,000/-", False, "emd"), Run(" within "),
        Run("60 days", False, "validity_days"), Run("."),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("value", "wrong"),
    [("Not Applicable", None), (HELD, None), ("next Monday", "Give the date"),
     ("05.13.2027 at 11.00 Hours, Office", "Give the date"),
     ("05.01.2027 at 11.00 Hours, ", "Give the date"),
     ("13.01.2027 at 11.00 Hours, Office", "Must be before")],
)  # fmt: skip
def test_the_conference_has_a_date_a_time_and_a_place(value: str, wrong: str | None) -> None:
    errors, _ = check_values(*draft(prebid=value))
    assert (wrong is None and errors == {}) or (wrong and wrong in errors["prebid"])


def test_the_class_is_named_in_the_list_of_papers() -> None:
    _, values = draft()
    row = next(r for r in asked(values) if r["code"] == "C2")
    assert "contractor in Class B & above, with the Public Works" in row["title"]
    bold = [r.text for r in _limits_bold(row["title"], values) if r.bold]
    assert bold == ["Class B & above"]


def test_the_limits_of_a_requirement_are_bold() -> None:
    text = ("Works: one work of 80% of the estimated cost (Rs. 854224/-), or two works of 50% of "
            "the estimated cost (Rs. 533890/-), completed in the last 5 years")  # fmt: skip
    found = _limits_bold(text, {})
    assert "".join(r.text for r in found) == text
    assert [r.text for r in found if r.bold] == [
        "80% of the estimated cost (Rs. 854224/-)", "50% of the estimated cost (Rs. 533890/-)",
        "last 5 years",
    ]  # fmt: skip


@needs_office
def test_a_draft_is_yellow_and_the_final_document_is_not() -> None:
    preview, final = made("DRAFT", prebid=HELD), made(None, prebid=HELD)
    assert preview.ok and final.ok, [c for c in [*preview.checks, *final.checks] if not c["ok"]]
    yellow = {r.text for r in runs(preview.files["dtp_docx"]) if r.font.highlight_color}
    assert {"Rs. 10,67,500/-", HELD, REGISTRATION, "Class B & above", "501/CND/2026-27"} <= yellow
    assert all(r.font.highlight_color in (None, WD_COLOR_INDEX.YELLOW)
               for r in runs(preview.files["dtp_docx"]))  # fmt: skip
    for name in ("dtp_docx", "notice_docx"):
        assert not any(r.font.highlight_color for r in runs(final.files[name]))
    amounts = [r for r in runs(final.files["dtp_docx"]) if r.text == "Rs. 10,67,500/-"]
    assert amounts and all(r.bold for r in amounts)
    assert pdf_text(preview.files["dtp"])[10:40] == pdf_text(final.files["dtp"])[10:40]


@needs_office
def test_the_conference_in_the_dtp() -> None:
    held = " ".join(" ".join(pdf_text(made(None, prebid=HELD).files["dtp"])).split())
    assert "1.2.1 The pre-tender conference will be held" in held
    assert "1.2.2 The clarifications" in held
    none = " ".join(" ".join(pdf_text(made(None).files["dtp"])).split())
    assert "1.2.1 Not applicable" in none and "1.2.2 Not applicable" in none
