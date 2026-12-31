"""The DTP and notice built from clauses: rules, choice of clauses, markup, Word, PDF, checks.

The documents are made from the real South Mumbai files and the real first master of its
clauses. Tests that need a PDF are skipped where LibreOffice is not installed.
"""

import io
import itertools
import zipfile
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import docx
import pytest
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

from app.core.problems import TooLarge, Unavailable, UnsupportedFile
from app.infrastructure.office import convert
from app.modules.clauses.importing import MasterError, check_master, docx_lines, read_master
from app.modules.drafting.documents import docx_build
from app.modules.drafting.documents.assemble import Printed, pick
from app.modules.drafting.documents.checks import (
    Read,
    boq_check,
    foreign_words,
    index_check,
    page_check,
)
from app.modules.drafting.documents.division import list_divisions, list_formats, list_work_types
from app.modules.drafting.documents.generate import Generated, check_docx, produce
from app.modules.drafting.documents.items import parse_sub_works
from app.modules.drafting.documents.markup import BlankError, fill, parse, problems
from app.modules.drafting.documents.pdf_export import Layout
from app.modules.drafting.documents.pdf_fill import FillError, pdf_text
from app.modules.drafting.documents.rules import calculate
from app.modules.drafting.documents.template import Setup, TenderTemplate, compose
from app.modules.drafting.documents.values import check_values, setup_blanks, setup_tokens
from app.modules.drafting.documents.xls_fill import has_macros, read_cells
from app.modules.drafting.drafts import new_fields, with_rules

FOLDER = Path(__file__).parents[2] / "domain/tender_templates/south_mumbai"
MASTERS = {fmt: read_master(FOLDER / f"clauses_{fmt}.txt") for fmt in ("A", "B")}
CLAUSES = MASTERS["A"]


def has_office() -> bool:
    try:
        convert._soffice()
    except Unavailable:
        return False
    return True


needs_office = pytest.mark.skipif(not has_office(), reason="LibreOffice is not installed")


def item(rate: Any, quantity: Any = 1, text: str = "Supplying and erecting as specified") -> Any:
    return {"description": text, "quantity": str(quantity), "unit": "Job", "rate": str(rate)}


FACTS: dict[str, Any] = {
    "notice_no": "31", "financial_year": "2026-27", "estimate_no": "OW/C/HA/4512/2026-27",
    "name_of_work": "Providing electrical work at the Old Customs House, Fort, Mumbai",
    "bid_start": "2027-01-04T13:00", "bid_end": "2027-01-12T13:00",
    "opening_at": "2027-01-13T14:00",
}  # fmt: skip


def template_for(works: list[str], office: str = "city") -> TenderTemplate:
    template = compose("south_mumbai", "B" if office == "mantralaya" else "A", office, works)
    assert template is not None and template.setup is not None
    return template


def values_for(template: TenderTemplate, items: dict[str, Any], **more: Any) -> dict[str, Any]:
    fields = new_fields(template)
    for name, value in {**FACTS, "items": items, **more}.items():
        fields[name] = {"value": value, "source": "officer"}
    return {n: e["value"] for n, e in with_rules(fields, template).items()}


def clauses_for(template: TenderTemplate, extra: list[Any] | None = None) -> list[Printed]:
    assert template.setup is not None
    rows = [
        SimpleNamespace(section=c.section, sort_order=c.sort_order, work_types=c.labels,
                        match_all=c.flags["match_all"], read=c)
        for c in [*MASTERS[template.setup.format.key], *(extra or [])]
    ]  # fmt: skip
    return [
        Printed(str(i), r.section, r.read.title, r.read.text, r.read.flags["locked"],
                tuple(r.work_types))
        for i, r in enumerate(pick(rows, template.setup))
    ]  # fmt: skip


def failed(made: Generated) -> dict[str, dict[str, Any]]:
    return {c["check"]: c for c in made.checks if not c["ok"]}


# --- the division's files -------------------------------------------------------------------


def test_every_division_file_can_be_used() -> None:
    for division in list_divisions():
        for fmt in list_formats(division.id):
            offices = [o.key for o in division.offices if o.format == fmt.key]
            works = [w.key for w in list_work_types(division.id)]
            assert offices and works
            for office in offices:
                assert compose(division.id, fmt.key, office, works) is not None


def test_a_wrong_setup_is_refused() -> None:
    for works in ([], ["ei", "ei"], ["plumbing"], ["maintenance"]):  # the last has no items
        assert compose("south_mumbai", "A", "city", works) is None
    assert compose("south_mumbai", "A", "nowhere", ["ei"]) is None
    assert compose("../x", "A", "city", ["ei"]) is None


# --- rules ---------------------------------------------------------------------------------

# Published tenders of notice 29 of 2026-27: cost, EMD, security deposit, fee before GST.
PUBLISHED = [
    ("city", 1571899, 15719, 32000, 500), ("city", 857092, 8571, 18000, 500),
    ("city", 9782456, 97825, 196000, 1000), ("city", 8442000, 84420, 169000, 1000),
    ("city", 3122485, 31225, 63000, 500), ("city", 2106165, 21062, 43000, 500),
    ("malabar_hill", 968171, 9700, 20000, 500), ("malabar_hill", 2100000, 21000, 42000, 500),
    ("malabar_hill", 3500604, 35100, 71000, 500), ("malabar_hill", 904020, 9100, 19000, 500),
    ("navin_vidhan_bhavan", 1084356, 10900, 22000, 500),
    ("navin_vidhan_bhavan", 1631740, 16400, 33000, 500),
]  # fmt: skip


@pytest.mark.parametrize(("office", "cost", "emd", "deposit", "fee"), PUBLISHED)
def test_the_rules_give_what_was_published(
    office: str, cost: int, emd: int, deposit: int, fee: int
) -> None:
    setup = template_for(["ei"], office).setup
    assert setup is not None
    got = {k: c.value for k, c in calculate({"items": {"ei": [item(cost)]}}, setup).items()}
    assert got["estimated_cost"] == str(cost)
    assert (got["emd"], got["security_deposit"]) == (str(emd), str(deposit))
    assert int(got["sd_initial"]) + int(got["sd_from_bills"]) == deposit
    assert got["tender_fee"] == str(fee * 118 // 100)


def test_paise_are_dropped_before_rounding_up() -> None:
    setup = template_for(["ei"], "malabar_hill").setup
    assert setup is not None
    got = calculate({"items": {"ei": [item(1910003)]}}, setup)
    assert got["emd"].value == "19100"  # 19,100.03


def test_periods_follow_the_kinds_of_work() -> None:
    def periods(works: list[str]) -> tuple[str, str, str]:
        setup = template_for(works).setup
        assert setup is not None
        got = calculate({}, setup)
        assert "emd" not in got  # no items yet
        return tuple(  # type: ignore[return-value]
            got[k].value for k in ("time_limit", "defect_liability", "defect_liability_after")
        )

    assert periods(["ei"]) == ("6 Months", "12 Months", "18 Months")
    assert periods(["manpower"]) == ("6 Months", "NIL", "NIL")
    assert periods(["ei", "manpower"]) == ("6 Months", "12 Months", "18 Months")  # the longest
    assert periods(["lift", "maintenance"]) == ("3 Years", "NIL", "NIL")  # it sets the periods


def test_an_officers_value_stays_and_is_only_warned_about() -> None:
    template = template_for(["ei"])
    values = values_for(template, {"ei": [item(857092)]}, emd="9000")
    assert values["emd"] == "9000" and values["security_deposit"] == "18000"
    errors, warnings = check_values(template, values)
    assert errors == {}
    assert [w["field"] for w in warnings] == ["emd"] and "8,571" in warnings[0]["message"]
    errors, _ = check_values(template, {**values, "estimated_cost": "900000"})
    assert "Schedule B total" in errors["estimated_cost"]


# --- items and requirements ----------------------------------------------------------------


def test_items_are_kept_by_kind_of_work() -> None:
    works, problem = parse_sub_works({"cctv": [item(2)], "ei": [item(1)]}, ["ei", "cctv"])
    assert problem is None and list(works) == ["ei", "cctv"]  # as picked, not as sent
    assert parse_sub_works({"ei": [item(1)]}, ["ei", "cctv"])[1] == "cctv: Add at least one item"
    assert "not part" in str(parse_sub_works({"lift": [item(1)]}, ["ei"])[1])


def test_requirements_are_joined_once_with_the_stricter_limit() -> None:
    setup = template_for(["ei", "lift"]).setup
    assert setup is not None
    rows = setup.requirements()
    codes = [r.code for r in rows]
    assert len(codes) == len(set(codes)) and {"C2", "X21"} <= set(codes)
    assert codes[:3] == ["C1", "C2", "C3"]
    similar = next(r for r in rows if r.code == "C4")
    assert "electrical installation or lift" in similar.params["similar_work_definition"]
    # A maintenance contract is asked for more in the Mantralaya format, and prints other periods
    for office, asked, period in (("city", False, "NIL"), ("mantralaya", True, "3 Months")):
        amc = template_for(["lift", "maintenance"], office).setup
        assert amc is not None and ("X30" in {r.code for r in amc.requirements()}) is asked
        assert calculate({}, amc)["defect_liability"].value == period
    # Lift works are asked for a lift licence instead of the PWD registration
    alone = template_for(["lift"]).setup
    assert alone is not None and "C2" not in {r.code for r in alone.requirements()}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"params": {"percent_of_estimated_cost": 5}}, "must be from 30 to 100"),
        ({"params": {"percent": 5}}, "unknown parameter"),
        ({"title": ""}, "write what is asked for"),
        ({"code": "C1"}, "used twice"),
        ({"check": "weather"}, "unknown check"),
        ({"check": None, "documents": [], "params": {}}, "which document"),
    ],
)
def test_a_wrong_requirement_is_named(change: dict[str, Any], message: str) -> None:
    template = template_for(["ei"])
    values = values_for(template, {"ei": [item(857092)]})
    rows = [dict(r) for r in values["requirements"]]
    at = next(i for i, r in enumerate(rows) if r["code"] == "C3")
    rows[at] = {**rows[at], **change}
    errors, _ = check_values(template, {**values, "requirements": rows})
    assert message in errors["requirements"] and f"Row {at + 1}" in errors["requirements"]


# --- which clauses are printed -------------------------------------------------------------


def test_clauses_are_picked_by_label() -> None:
    def clause(section: str, order: int, *labels: str, every: bool = False) -> Any:
        return SimpleNamespace(
            section=section, sort_order=order, work_types=list(labels), match_all=every
        )

    everywhere = clause("conditions", 1)
    lift = clause("additional_conditions", 1, "lift")
    either = clause("additional_conditions", 2, "ei", "cctv")
    both = clause("additional_conditions", 3, "ei", "fire", every=True)
    workers = clause("manpower_conditions", 1, "manpower")
    cctv_spec, ei_spec = clause("specifications", 1, "cctv"), clause("specifications", 2, "ei")
    every = [workers, ei_spec, cctv_spec, both, either, lift, everywhere]

    def picked(*works: str) -> list[Any]:
        setup = template_for(list(works)).setup
        assert setup is not None
        return pick(every, setup)

    assert picked("cctv") == [everywhere, either, cctv_spec]
    # once, though both labels match; the specifications in the order the works were picked
    assert picked("ei", "cctv") == [everywhere, either, ei_spec, cctv_spec]
    assert picked("cctv", "ei") == [everywhere, either, cctv_spec, ei_spec]
    assert picked("ei", "fire") == [everywhere, either, both, ei_spec]
    assert picked("lift") == [everywhere, lift]
    assert picked("manpower") == [everywhere, workers]


# --- markup --------------------------------------------------------------------------------


def test_markup() -> None:
    text = (
        "# TITLE\n\n> middle\n>> right\n\nOne **bold {emd}** word\nsecond line\n\n"
        "(a) first\n1.2 second\n60 days is not a list\n\n| a // b | {emd} |\n===\n{schedule_b}"
    )
    blocks = list(parse(text, {"emd": "8571"}))
    assert [b.kind for b in blocks] == [
        "heading", "centre", "right", "paragraph", "list", "list", "paragraph", "table", "page",
        "drawn",
    ]  # fmt: skip
    assert [(r.text, r.bold) for r in blocks[3].runs] == [
        ("One ", False), ("bold ", True), ("8571", True), (" word\nsecond line", False),
    ]  # fmt: skip
    assert (blocks[4].marker, blocks[5].marker) == ("(a)", "1.2")
    assert blocks[7].rows[0][0][0].text == "a\nb"


def test_a_value_is_never_read_as_markup() -> None:
    block = next(parse("| {name_of_work} |", {"name_of_work": "Block A | **B** {emd}"}))
    assert [[r.text for r in cell] for cell in block.rows[0]] == [["Block A | **B** {emd}"]]


def test_a_blank_without_a_value_is_an_error() -> None:
    with pytest.raises(BlankError, match="emd"):
        fill("Rs. {emd}/-", {})
    assert fill("Name{call_text}.", {"call_text": " (2nd Call)"}) == "Name (2nd Call)."
    assert problems("a {b} c") == [] and len(problems("{x and **y\n\nsee {schedule_b} here")) == 3


def test_every_blank_a_clause_may_use_has_a_value() -> None:
    template = template_for(["ei"])
    assert template.setup is not None
    tokens = setup_tokens(template.setup, values_for(template, {"ei": [item(857092)]}))
    assert setup_blanks(template.fields) - set(tokens) == set()


# --- the first master of South Mumbai's clauses --------------------------------------------


@pytest.mark.parametrize("fmt", ["A", "B"])
def test_the_masters_have_no_mistakes_and_none_of_the_known_faults(fmt: str) -> None:
    clauses = MASTERS[fmt]
    assert check_master("south_mumbai", fmt, clauses) == []
    text = "\n".join(c.text for c in clauses)
    for fault in ("1180 Days", "180 Days", "13 Years", "868020", "thewho", "Wakdewadi", "8571",
                  "857092", "High Court", "Nil** /years", "3795556", "37956", "Police", "**y**",
                  "Insert tile", "IEMs hate"):  # fmt: skip
        assert fault not in text, fault
    numbered = {c.title.split(" - ")[0] for c in clauses if c.title.startswith("Clause ")}
    assert {f"Clause {n}" for n in range(1, 64) if n != 30} <= numbered  # none was lost


def test_the_import_file_is_checked(tmp_path: Path) -> None:
    file = tmp_path / "m.txt"
    file.write_text(
        '[[clause section=conditions title="A" locked=yes]]\nRs. {emd}\n'
        '[[clause section=nowhere title="B" labels=boats]]\nRs. {weather}\n'
        '[[clause section=conditions title="C" labels=ei,cctv]]\n{cctv_cameras} cameras\n'
        '[[clause section=conditions title="D" labels=cctv]]\n{cctv_cameras} cameras\n',
        encoding="utf-8",
    )
    found = "\n".join(check_master("south_mumbai", "A", read_master(file)))
    for part in ("can't have blanks: emd", "unknown section 'nowhere'", "label: boats", "weather",
                 "line 5, C: no field of the form fills: cctv_cameras"):  # fmt: skip
        assert part in found
    assert "D:" not in found
    file.write_text("[[clause section=conditions]]\n", encoding="utf-8")
    with pytest.raises(MasterError, match="line 1"):
        read_master(file)


def test_a_word_master_becomes_markup() -> None:
    doc = docx.Document()
    doc.add_paragraph('[[clause section=conditions title="A"]]')
    line = doc.add_paragraph("Pay ")
    line.add_run("Rs. {emd}").bold = True
    line.add_run(" online")
    doc.add_paragraph("Middle").alignment = 1
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "x", "y"
    out = io.BytesIO()
    doc.save(out)
    lines = [x for x in docx_lines(out.getvalue()) if x]
    assert lines[1:] == ["Pay **Rs. {emd}** online", "> Middle", "| x | y |"]
    doc.add_paragraph("numbered by Word", style="List Number")
    doc.paragraphs[-1]._p.get_or_add_pPr().get_or_add_numPr()
    out = io.BytesIO()
    doc.save(out)
    with pytest.raises(MasterError, match="type its number"):
        docx_lines(out.getvalue())


# --- the finished documents ----------------------------------------------------------------


@needs_office
def test_the_documents_of_a_combined_work() -> None:
    template = template_for(["ei", "cctv"])
    items = {
        "ei": [item(1200, 140, "Point wiring"), item("2350.50", 60, "LED panel light")],
        "cctv": [item(8450, 24, "IP dome camera")],
    }
    values = values_for(template, items, call_no="2")
    assert check_values(template, values)[0] == {}
    made = produce(template, values, "DRAFT - NOT APPROVED", clauses_for(template))
    assert made.ok, failed(made)
    assert set(made.files) == {"dtp", "dtp_docx", "notice", "notice_docx", "boq"}

    pages = pdf_text(made.files["dtp"])
    text = " ".join(" ".join(pages).split())
    assert "Sub-Work 1: Electrical installation (EI)" in text and "Sub-Work 2: CCTV" in text
    assert "Grand total of all sub-works 511830.00" in text
    assert "Mumbai (2nd Call)" in text
    # nothing of another kind of work
    for foreign in ("tests of lift", "outsourcing agency", "comprehensive maintenance"):
        assert foreign not in text
    # the index says where Schedule B is
    assert "SCHEDULE 'B'" in pages[-1] and f"Schedule 'B' {len(pages)} {len(pages)}" in text

    cells = read_cells(made.files["boq"], [(4, 0), (12, 3), (12, 5)])
    assert cells[(12, 5)] == 511830.0 and cells[(12, 3)] == 1.0
    assert "Old Customs House" in cells[(4, 0)] and has_macros(made.files["boq"])

    word = docx.Document(io.BytesIO(made.files["dtp_docx"]))
    assert any("CONDITIONS OF CONTRACT" in c.text for t in word.tables for c in t.columns[-1].cells)
    with zipfile.ZipFile(io.BytesIO(made.files["dtp_docx"])) as packed:
        header = "".join(packed.read(n).decode() for n in packed.namelist() if "header" in n)
    assert "DRAFT - NOT APPROVED" in header


@needs_office
def test_the_final_text_is_the_previewed_text() -> None:
    template = template_for(["manpower"], "navin_vidhan_bhavan")
    values = values_for(template, {"manpower": [item(1084356)]})
    clauses = clauses_for(template)
    preview = produce(template, values, "DRAFT - NOT APPROVED", clauses)
    assert preview.printed is not None
    again = [Printed.from_saved(row) for row in preview.printed]
    final = produce(template, values, None, again)
    assert final.ok and final.printed == preview.printed
    assert "outsourcing agency" in " ".join(pdf_text(final.files["dtp"]))
    assert b"NOT APPROVED" not in final.files["dtp_docx"]


@needs_office
@pytest.mark.parametrize(
    ("sentence", "check", "detail"),
    [
        ("The work shall be tested at Jal Vihar bungalow.", "no_old_place", "Jal Vihar"),
        ("The lifts shall be tested for all leads and lifts.", "no_wrong_work", "Lift"),
    ],
)
def test_text_of_another_tender_is_found(sentence: str, check: str, detail: str) -> None:
    template = template_for(["ei"])
    planted = SimpleNamespace(
        section="conditions", sort_order=99999, labels=[], title="Planted", text=sentence,
        flags={"match_all": False, "locked": False},
    )  # fmt: skip
    made = produce(template, values_for(template, {"ei": [item(857092)]}), None,
                   clauses_for(template, [planted]))  # fmt: skip
    found = failed(made)
    assert set(found) == {check} and detail in found[check]["detail"]
    page = pdf_text(made.files["dtp"])[found[check]["page"] - 1].replace("\r\n", "\n").split("\n")
    assert detail.lower() in page[found[check]["line"] - 1].lower()


@needs_office
def test_an_edited_word_file_is_checked() -> None:
    template = template_for(["ei"])
    values = values_for(template, {"ei": [item(857092)]})
    clauses = clauses_for(template)
    made = produce(template, values, None, clauses)
    data = made.files["dtp_docx"]
    assert all(c["ok"] for c in check_docx(template, values, clauses, "dtp", data))

    word = docx.Document(io.BytesIO(data))
    for text in word.element.body.iter(qn("w:t")):  # the conditions stand in a table
        text.text = (text.text or "").replace("more than 12 months", "more than 6 months")
    word.add_paragraph("As done at Raj Bhavan.")
    out = io.BytesIO()
    word.save(out)
    found = {c["check"] for c in check_docx(template, values, clauses, "dtp", out.getvalue())
             if not c["ok"]}  # fmt: skip
    assert found == {"locked_intact", "no_old_place"}


def test_nothing_is_made_without_clauses() -> None:
    template = template_for(["ei"])
    with pytest.raises(FillError, match="no clauses yet"):
        produce(template, values_for(template, {"ei": [item(1)]}), None, [])


# --- checks by themselves ------------------------------------------------------------------


def _setup() -> Setup:
    setup = template_for(["ei"]).setup
    assert setup is not None
    return setup


def test_text_at_the_edge_of_a_page_is_found() -> None:
    foot = "Signature of Contractor No. of Corrections Executive Engineer"
    top = "{} For Dy.Ex.Engineer\n" + foot + "\n"
    # Page 2 starts with its own number; an item of a table goes over to page 3, below the
    # repeated heading; the footer's words are also in the text
    pages = [
        top.format(1) + "first",
        top.format(2) + "2. Rule two of the Executive Engineer\n7 Supplying and erecting a pole "
        "of nine metres Each 100.00",
        top.format(3) + "No Item Unit Rate with its foundation and all fittings",
    ]
    read = Read.of("dtp", pages, _setup())
    assert read.has("2. Rule two of the Executive Engineer")
    item_text = "Supplying and erecting a pole of nine metres with its foundation and all fittings"
    assert read.has(item_text)
    assert not read.has(item_text.replace("nine metres with", "nine metres painted with"))
    assert not read.has(item_text.replace("nine", "ten"))
    assert not read.has("first Rule two, which is not so")


def test_an_empty_page_is_a_mistake() -> None:
    foot = "Signature of Contractor No. of Corrections Executive Engineer"
    pages = [f"{n} For Dy.Ex.Engineer\n{text}\n{foot}" for n, text in enumerate(("a", "", "c"), 1)]
    assert page_check(Read.of("dtp", pages[:1], _setup()))["ok"] is True
    found = page_check(Read.of("dtp", pages, _setup()))
    assert found["ok"] is False and found["page"] == 2


@needs_office
def test_headings_and_signatures_are_not_parted_by_a_page() -> None:
    template = template_for(["ei"])
    values = values_for(template, {"ei": [item(857092)]})
    made = produce(template, values, None, clauses_for(template))
    dtp = docx.Document(io.BytesIO(made.files["dtp_docx"]))
    lines = [p for p in dtp.paragraphs if p.text.strip()]
    headings = [p for p in lines if p.runs and all(r.bold for r in p.runs if r.text.strip())]
    left = [p for p in headings if p.alignment != WD_ALIGN_PARAGRAPH.RIGHT]
    assert len(left) > 20 and all(p.paragraph_format.keep_with_next for p in left)
    for above, line in itertools.pairwise(dtp.paragraphs):
        if line.alignment == WD_ALIGN_PARAGRAPH.RIGHT and above._p.getnext() is line._p:
            assert above.paragraph_format.keep_with_next, line.text


def test_marathi_is_looked_for_in_the_word_file() -> None:
    doc = docx.Document()
    doc.add_paragraph("करारनामा प्रतिज्ञापत्र")
    out = io.BytesIO()
    doc.save(out)
    read = Read.of("dtp", ["(drawn letters)"], _setup(), out.getvalue())
    assert read.has("करारनामा  प्रतिज्ञापत्र") and not read.has("करार रद्द")
    assert not read.has("Agreement")


def test_words_of_the_officer_are_allowed() -> None:
    pages = ["Lift lobby wiring at\r\nRaj\r\nBhavan, all leads and lifts"]
    read = Read.of("dtp", pages, _setup())
    values = {"name_of_work": "Wiring of the lift lobby at Raj Bhavan"}
    assert all(c["ok"] for c in foreign_words(read, values, _setup()))
    found = [c for c in foreign_words(read, {}, _setup()) if not c["ok"]]
    assert [(c["check"], c["page"], c["line"]) for c in found] == [
        ("no_old_place", 1, 2), ("no_wrong_work", 1, 1),
    ]  # fmt: skip


def test_a_wrong_index_is_found() -> None:
    clauses = [Printed("1", "conditions", "A", "First words", False)]
    read = Read.of("dtp", ["Cover", "First words"], _setup())
    assert index_check(Layout(2, {"conditions": 2}), read, clauses, {})["ok"]
    assert not index_check(Layout(2, {"conditions": 1}), read, clauses, {})["ok"]
    assert not index_check(Layout(3, {"conditions": 2}), read, clauses, {})["ok"]


def test_a_boq_with_another_amount_is_found() -> None:
    cells = [{"cell": [12, 5], "field": "estimated_cost", "text": "100"}]
    read = {(12, 5): 100.0, (1, 0): "BoQ_Ver4.0"}
    assert all(c["ok"] for c in boq_check(cells, read, "BoQ_Ver4.0", True, 100))
    assert not boq_check(cells, read, "BoQ_Ver4.0", True, 101)[0]["ok"]
    assert not boq_check(cells, read, "BoQ_Ver3.0", True, 100)[1]["ok"]
    assert Decimal("100") == Decimal(str(read[(12, 5)]))


# --- uploaded Word files -------------------------------------------------------------------


def _packed(**files: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as packed:
        for name, text in files.items():
            packed.writestr(name.replace("__", "/").replace("_xml", ".xml"), text)
    return out.getvalue()


def test_an_upload_that_would_fetch_something_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(UnsupportedFile):
        convert.only_text(b"not a zip")
    with pytest.raises(UnsupportedFile):
        convert.only_text(_packed(other_xml="<a/>"))
    rel = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="r1" Type="http://x/{kind}" Target="http://x/" TargetMode="External"/>'
        "</Relationships>"
    )
    for kind, refused in (("hyperlink", False), ("image", True), ("attachedTemplate", True)):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as packed:
            packed.writestr("word/document.xml", "<a/>")
            packed.writestr("word/_rels/document.xml.rels", rel.format(kind=kind))
        if refused:
            with pytest.raises(UnsupportedFile, match=kind):
                convert.only_text(out.getvalue())
        else:
            convert.only_text(out.getvalue())
    monkeypatch.setattr(convert, "MOST_UNPACKED", 3)
    with pytest.raises(TooLarge):
        convert.only_text(_packed(word__document_xml="<aaaa/>"))


def test_a_form_whose_text_was_changed_is_still_printed() -> None:
    """The measured layout is for the form as published; another one is drawn plainly."""
    template = template_for(["ei"])
    setup = template.setup
    assert setup is not None and setup.format.look
    title = "Form No. II: similar works carried out"
    text = (
        "# FORM No. II\n\n| Sr. No. | Name of work | Cost |\n| 1 | A lift | 5 |\n| 2 | A pump | 6 |"
    )
    clause = Printed("1", "statements", title, text, locked=False)
    content = docx_build.Content(setup, {}, [], {}, Layout(1, {"statements": 1}))
    made = docx.Document(
        io.BytesIO(docx_build.build([clause], template.folder / setup.format.style, content))
    )
    assert [c.text for c in made.tables[0].rows[2].cells] == ["2", "A pump", "6"]


def test_the_marks_of_a_clause_that_set_its_look() -> None:
    text = "++line++ ~~slant~~ !!red!! ^^small^^ see {page_notice}\n\n"
    text += "---\n\n@24\n\n| A | < |\n| ^ | B // // C |"
    first, rule, space, table = parse(text, {"page_notice": "4"})
    shown = {r.text: r for r in first.runs}
    assert shown["line"].underline and shown["slant"].italic and shown["red"].red
    assert shown["small"].small and shown["4"].page == "notice"
    assert (rule.kind, space.kind, space.points) == ("rule", "space", 24)
    assert [getattr(c, "into", "") for row in table.rows for c in row] == ["", "<", "^", ""]
    assert table.rows[1][1][0].text == "B\n\nC"
    assert problems("!!red") == ["a !! without its partner"]
