"""The division templates made from real tenders (Nashik, Nanded, Kolhapur, Chandrapur,
Amravati): each makes its DTP, notice and BOQ from the officer's values and items, with
every value of the sample tender gone and every check passing."""

import pytest

from app.modules.drafting.documents.generate import generate
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import list_tender_templates, load_tender_template
from app.modules.drafting.documents.values import check_values
from app.modules.drafting.documents.xls_fill import has_macros
from tests.test_tender_dhule import ITEMS

# 32256.00 + 71627.85 + 1292160.00 = 13,96,043.85 -> 13,96,044 (see test_tender_dhule)
COMMON = {
    "notice_no": "41",
    "financial_year": "2026-27",
    "name_of_work": "Providing and erecting decorative street light poles at the temple "
    "premises, Tal. Shahada, Dist. Nandurbar",
    "items": ITEMS,
    "estimated_cost": "1396044",
    "emd": "14000",
    "security_deposit": "28000",
    "sd_initial": "14000",
    "sd_from_bills": "14000",
    "tender_fee": "590",
    "bid_start": "2026-12-05T10:00",
    "download_end": "2026-12-12T17:45",
    "bid_end": "2026-12-12T15:00",
    "opening_at": "2026-12-14T15:05",
    "financial_opening_at": "2026-12-16T12:00",
}
OWN = {
    "nashik_b1_v1": {
        "estimate_no": "3104/2026-27", "completion_months": "4",
        "class_of_contractor": "Class A & The Contractor should have Experience of Similar "
        "type of work",
        "defect_from_completion": "15 Months For EI & 39 Months for LED Fitting",
        "defect_after_commissioning": "12 Months for EI & 36 months for LED Fitting Works",
    },
    "nanded_b1_v1": {
        "estimate_no": "OW/HNL/C/3104 /2026-27", "work_sr_no": "2 / 5",
        "completion_period": "90 Days", "similar_work_amount": "418813",
        "class_of_contractor": 'Valid Electrical Contractor License and Registered Electrical '
        'Contractor Class "A" issued by PWD (Elect), Govt. of Maharashtra.',
    },
    "kolhapur_b1_v1": {
        "estimate_no": "3104 of 2026-27", "completion_period": "90 Days",
        "similar_work_type": "SITC of street lighting", "similar_work_amount": "418813",
        "defect_from_completion": "12 Months for Electrical Installation, 36 Months for LED",
        "defect_after_commissioning": "16 Months for Electrical Installation, 40 Months for LED",
    },
    "chandrapur_b1_v1": {
        "estimate_no": "3104/CND/2026-27", "work_no": "02", "completion_period": "90 Days",
        "qualify_one": "1116835", "qualify_two": "698022", "qualify_three": "558418",
    },
    "amravati_b1_v1": {
        "estimate_no": "3104/EE/BLD/2026-27", "completion_days": "120",
        "completion_months": "4",
    },
}  # fmt: skip
# What each sample tender printed; none of it may be left.
OLD = {
    "nashik_b1_v1": ["3123/2026", "Dindori", "3802475", "38100", "Thirty Eight Thousand"],
    "nanded_b1_v1": ["1366 /2026", "Hingoli", "7570311", "75800", "2271093", "23.11.2026"],
    "kolhapur_b1_v1": ["131206", "Medha", "3837310", "38400", "38500", "1151193", "Fiffing"],
    "chandrapur_b1_v1": ["389/CND", "Govt Hospital", "10,67,782", "10,700", "11,000", "RECALL"],
    "amravati_b1_v1": ["1540/EE", "Birsing", "BIRSING", "1,37,88,596", "1,38,000", "One Crore"],
}


OLD_ESTIMATE_NO = {
    "nashik_b1_v1": "3123/2026-27",
    "nanded_b1_v1": "OW/HNL/R/1366 /2026-27",
    "kolhapur_b1_v1": "131206 of 2026-27",
    "chandrapur_b1_v1": "389/CND/2026-27",
    "amravati_b1_v1": "1540/EE/BLD/2025-26",
    "dhule_b1_v1": "2185/2026-27",
}


def values_for(key: str) -> dict[str, object]:
    template = load_tender_template(key)
    assert template is not None
    names = {f.name for f in template.fields}
    values = {k: v for k, v in {**COMMON, **OWN[key]}.items() if k in names}
    for f in template.fields:
        if f.default and f.name not in values:
            values[f.name] = f.default
    return values


@pytest.mark.parametrize("key", sorted(OWN))
def test_division_template_makes_all_three_documents(key: str) -> None:
    template = load_tender_template(key)
    assert template is not None
    values = values_for(key)
    errors, _ = check_values(template, values)
    assert errors == {}, errors
    in_steps = sorted(n for s in template.steps for n in s.fields)
    assert in_steps == sorted(f.name for f in template.fields)

    made = generate(template, values)
    assert made.ok, [c for c in made.checks if not c["ok"]]
    pages = pdf_text(made.files["dtp"])
    text = " ".join(pages)
    for old in OLD[key]:
        assert old not in text, f"{old!r} is still in the {key} DTP"
    assert "SCHEDULE - B" in text and "1396043.85" in text  # the officer's items, drawn
    assert any("3104" in p for p in pdf_text(made.files["notice"]))
    assert has_macros(made.files["boq"])


@pytest.mark.parametrize("key", sorted(OLD_ESTIMATE_NO))
def test_the_old_tenders_estimate_number_is_refused_in_the_form(key: str) -> None:
    template = load_tender_template(key)
    assert template is not None
    errors, _ = check_values(template, {"estimate_no": OLD_ESTIMATE_NO[key]})
    assert "is from the old tender" in errors["estimate_no"]


@pytest.mark.parametrize("key", [t.key for t in list_tender_templates()])
def test_the_forms_examples_can_be_used(key: str) -> None:
    """The form once suggested the old tender's estimate number, which is then refused."""
    template = load_tender_template(key)
    assert template is not None
    for f in template.fields:
        assert not [old for old in template.old_tender if old in (f.example or "")], f.name
    errors, _ = check_values(template, {"estimate_no": template.field("estimate_no").example})
    assert "estimate_no" not in errors


def test_the_finished_documents_are_still_checked_for_the_old_tender() -> None:
    template = load_tender_template("nashik_b1_v1")
    assert template is not None
    old = OLD_ESTIMATE_NO["nashik_b1_v1"]
    made = generate(template, {**values_for("nashik_b1_v1"), "estimate_no": old})
    failed = [c for c in made.checks if not c["ok"]]
    assert [(c["document"], c["check"]) for c in failed] == [("dtp", "old_tender_removed")]
    assert failed[0]["detail"] == "From the old tender: 3123/2026"


def test_page_text_of_other_rows_is_untouched() -> None:
    """Kolhapur page 19 has two fonts of the same name; rewriting the page must not merge
    them (that once turned row 15 into boxes)."""
    template = load_tender_template("kolhapur_b1_v1")
    assert template is not None
    made = generate(template, values_for("kolhapur_b1_v1"))
    page = pdf_text(made.files["dtp"])[18]
    assert "Required Technical Personnel on the roll of the Bidder" in page
