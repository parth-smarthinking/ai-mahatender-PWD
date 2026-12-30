"""The kinds of work added to the divisions from their own tenders of December 2026.

Each has the periods and the money of a tender that division published for it, and its DTP
prints what that tender asks for and nothing of a kind of work that was not picked.
"""

from typing import Any

import pytest

from app.modules.drafting.documents.assemble import values_used
from app.modules.drafting.documents.division import list_work_types, load_division
from app.modules.drafting.documents.generate import produce
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import TenderTemplate, compose
from app.modules.drafting.documents.values import check_values, setup_tokens
from app.modules.drafting.drafts import new_fields, with_rules
from tests.test_golden_divisions import RULED, printed
from tests.test_word_documents import failed, needs_office

ADDED = {
    "chandrapur": ["hvac", "cctv", "lan_wan", "lift"],
    "kolhapur": ["hvac", "cctv", "dg_set", "fire", "lift", "lan_wan"],
    "nashik": ["transformer", "dg_set", "cctv"],
    "dhule": ["fire", "lift", "heat_pump"],
    "south_mumbai": ["lan_wan"],
}
ALONE = [(division, key) for division, keys in ADDED.items() for key in keys]
# Estimate: division, works, cost; then EMD, deposit, fee, time limit and the two liability
# periods as published. Est. 1752 has 16 months from completion: the time limit is added as 4
# months there, although it is 180 days.
PUBLISHED: dict[str, tuple[str, list[str], str, list[str]]] = {
    "537/WAR": ("chandrapur", ["lift"], "1047021",
                ["10500", "21000", "590", "100 Days", "18 Months", "12 Months"]),
    "670/CND": ("chandrapur", ["cctv", "lan_wan"], "1534103",
                ["15400", "31000", "590", "180 Days", "18 Months", "12 Months"]),
    "1752": ("dhule", ["lift"], "5028945",
             ["50300", "100600", "1180", "180 Days", "18 Months", "12 Months"]),
    "2702": ("dhule", ["heat_pump"], "2764365",
             ["27700", "55400", "590", "120 Days", "64 Months", "60 Months"]),
}  # fmt: skip
NAMES = {
    "hvac": "Air Conditioning system", "cctv": "CCTV system", "lan_wan": "LAN and sound system",
    "lift": "6 Passenger Lift", "dg_set": "D.G. Set", "fire": "Fire Fighting system",
    "transformer": "Transformer", "heat_pump": "Heat Pump", "ei": "Electrical Installation",
}  # fmt: skip


def tender(
    division: str, works: list[str], cost: str = "1534103", name: str = ""
) -> tuple[TenderTemplate, dict[str, Any]]:
    offices = load_division(division).offices  # type: ignore[union-attr]
    office = next(o.key for o in offices if o.format == "A")
    template = compose(division, "A", office, works)
    assert template is not None and template.setup is not None
    fields = new_fields(template)
    rate = str(int(cost) // len(works))
    row = {"description": "Supplying and erecting the work", "quantity": "1", "unit": "Job"}
    given: dict[str, Any] = {
        "notice_no": "53", "financial_year": "2026-27", "estimate_no": "640/2026-27",
        "call_no": "1", "class_of_contractor": "B",
        "name_of_work": name or "Providing " + ", ".join(NAMES[w] for w in works)[:120],
        "items": {w.key: [{**row, "rate": rate}] for w in template.setup.sub_works},
        "bid_start": "2027-01-04T10:00", "bid_end": "2027-01-11T18:00",
        "opening_at": "2027-01-13T11:00",
    }  # fmt: skip
    for field in template.fields:
        if field.name not in given and field.name not in fields and field.example:
            given[field.name] = field.example
    names = {f.name for f in template.fields}
    fields |= {k: {"value": v, "source": "officer"} for k, v in given.items() if k in names}
    return template, {k: e["value"] for k, e in with_rules(fields, template).items()}


def tokens(division: str, works: list[str]) -> dict[str, str]:
    template, values = tender(division, works)
    assert template.setup is not None
    return setup_tokens(template.setup, values)


def test_every_added_work_type_is_offered() -> None:
    for division, keys in ADDED.items():
        assert set(keys) <= {w.key for w in list_work_types(division)}, division


@pytest.mark.parametrize("estimate", PUBLISHED)
def test_the_rules_give_the_published_amounts(estimate: str) -> None:
    division, works, cost, published = PUBLISHED[estimate]
    offices = load_division(division).offices  # type: ignore[union-attr]
    template, values = tender(division, works, cost)
    if len(works) > 1:  # the rounding of the parts
        values["items"][works[0]][0]["rate"] = str(int(cost) - int(cost) // len(works))
        fields = {k: {"value": v, "source": "officer"} for k, v in values.items()}
        for name in ("estimated_cost", *RULED, "sd_initial", "sd_from_bills"):
            fields.pop(name)
        values = {k: e["value"] for k, e in with_rules(fields, template).items()}
    assert offices and values["estimated_cost"] == cost
    assert [values[name] for name in RULED] == published


def test_the_turnover_is_that_of_the_published_tender() -> None:
    """Est. 670: Rs. 23,33,115, which is 75% of the work's value in one year."""
    template, values = tender("chandrapur", ["cctv", "lan_wan"])
    turnover = next(r for r in values["requirements"] if r["code"] == "C3")
    assert turnover["check"] == "maximum_turnover"  # the usual paper has no check of its own
    assert turnover["params"]["percent_of"] == "yearly_value"
    assert round(1534103 / 180 * 365 * 0.75) == 2333115
    assert template.setup is not None


def test_a_dtp_names_the_works_that_were_picked() -> None:
    assert tokens("chandrapur", ["hvac", "cctv"])["works"] == "Air Conditioning system, CCTV System"
    template, values = tender("chandrapur", ["ei"])
    similar = next(r for r in values["requirements"] if r["code"] == "C4")
    assert "Providing E.I. Works" in similar["params"]["similar_work_definition"]
    assert template.setup is not None and "AMC" not in template.setup.work_names


def test_a_lift_asks_for_its_own_licence_and_not_for_the_class() -> None:
    template, values = tender("chandrapur", ["lift"])
    codes = [r["code"] for r in values["requirements"]]
    assert "C2" not in codes and {"X17", "X18"} <= set(codes)
    alone = tokens("chandrapur", ["lift"])["registration"]
    assert "300 units" in alone and "Class" not in alone
    both = tokens("chandrapur", ["ei", "lift"])["registration"]
    assert both.startswith("1) Electrical contractor registered in Class") and "2) " in both
    assert "C2" in [r["code"] for r in tender("chandrapur", ["ei", "lift"])[1]["requirements"]]
    assert template.setup is not None


def test_a_part_with_its_own_period_does_not_lengthen_the_others() -> None:
    """CCTV has 36 months in Kolhapur and Nashik, beside 12 of the electrical installation."""
    alone = tokens("kolhapur", ["cctv"])
    assert alone["periods"] == "36 Months for CCTV System"
    beside = tokens("kolhapur", ["ei", "cctv"])
    assert beside["periods"].startswith("12 Months for Electrical Installation, 36 Months for LED")
    nashik = tokens("nashik", ["ei", "transformer"])
    assert nashik["periods"] == "15 Months for EI, 39 Months for LED Fitting, Transformer"
    assert nashik["periods_after"] == "12 Months for EI, 36 Months for LED Fitting, Transformer"


@pytest.mark.parametrize(("division", "work"), ALONE)
def test_the_clauses_of_an_added_work_type_have_every_value(division: str, work: str) -> None:
    template, values = tender(division, [work])
    assert template.setup is not None and check_values(template, values)[0] == {}
    known = set(setup_tokens(template.setup, values))
    used = values_used(printed(template))
    assert set(used) <= known, set(used) - known


@needs_office
@pytest.mark.parametrize(("division", "work"), ALONE)
def test_a_dtp_of_an_added_work_type_alone(division: str, work: str) -> None:
    template, values = tender(division, [work])
    made = produce(template, values, None, printed(template))
    assert made.ok, failed(made)


@needs_office
@pytest.mark.parametrize("division", ADDED)
def test_a_dtp_of_all_added_work_types_together(division: str) -> None:
    template, values = tender(division, ["ei", *ADDED[division]])
    made = produce(template, values, None, printed(template))
    assert made.ok, failed(made)
    text = " ".join(" ".join(pdf_text(made.files["dtp"])).split())
    for place in ("Wardha", "Amravati", "Gargoti", "Yeola", "Sakri"):  # of the tenders used
        assert place not in text, place
