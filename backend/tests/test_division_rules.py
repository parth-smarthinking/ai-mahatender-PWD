"""What other divisions than South Mumbai do differently, tried on South Mumbai's setup."""

from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.criteria.checks import TenderFacts, turnover_minimum
from app.modules.drafting.documents import docx_build
from app.modules.drafting.documents.assemble import Printed
from app.modules.drafting.documents.checks import word_text
from app.modules.drafting.documents.division import Column, ScheduleB
from app.modules.drafting.documents.items import parse_items, parse_sub_works
from app.modules.drafting.documents.pdf_export import Layout
from app.modules.drafting.documents.rules import calculate
from app.modules.drafting.documents.template import Setup
from app.modules.drafting.documents.values import setup_tokens
from tests.test_word_documents import FOLDER, item, template_for


def _setup() -> Setup:
    setup = template_for(["ei"]).setup
    assert setup is not None
    money = setup.division.money_rules
    twice = money.security_deposit.model_copy(update={"of": "emd", "percent": 200.0})
    rules = money.model_copy(update={"security_deposit": twice})
    words = Column(key="rate_words", title="In words", width=15)
    form = ScheduleB(columns=[*ScheduleB().columns, words], total="TOTAL", words_upper=True)
    return replace(
        setup,
        office=setup.office.model_copy(update={"emd_rounding": "hundred"}),
        division=setup.division.model_copy(update={"money_rules": rules}),
        format=setup.format.model_copy(
            update={"schedule_b": form, "time_limit_added_to": "defect_liability"}
        ),
    )


ROWS = [item(7190211), item("-19.95", 1, "Taking away old fans")]


def test_the_deposit_is_twice_the_emd_and_the_time_limit_is_added() -> None:
    found = calculate({"items": {"ei": ROWS}, "time_limit": "120 Days"}, _setup())
    assert found["estimated_cost"].value == "7190191"
    assert (found["emd"].value, found["security_deposit"].value) == ("72000", "144000")
    assert found["defect_liability"].value == "16 Months"  # 12, and 4 of the work itself
    assert found["defect_liability_after"].value == "18 Months"


def test_more_forms_of_the_period_and_the_years() -> None:
    tokens = setup_tokens(_setup(), {"time_limit": "120 Days", "financial_year": "2026-27"})
    assert tokens["time_limit_words"] == "One Hundred Twenty Days"
    assert tokens["time_limit_months"] == "4 Months"
    assert tokens["last_five_years"] == "2021-22, 2022-23, 2023-24, 2024-25, 2025-26"


def test_credits_and_rates_in_words_in_schedule_b() -> None:
    setup = _setup()
    works, problem = parse_sub_works({"ei": ROWS}, ["ei"])
    assert problem is None
    content = docx_build.Content(setup, works, [], setup_tokens(setup, {}), Layout(1, {}))
    made = docx_build.build(
        [Printed("1", "schedule_b", "B", "{schedule_b}", False)],
        FOLDER / "format_A.docx", content, None, marked=False,
    )  # fmt: skip
    text = word_text(made)
    assert "Rs minus nineteen And ninety-five paisa only" in text and "TOTAL" in text
    assert "RUPEES SEVENTY-ONE LAKHS NINETY THOUSAND ONE HUNDRED NINETY-ONE ONLY" in text
    assert parse_sub_works({"ei": [item("-5")]}, ["ei"])[1] is not None  # only credits
    assert parse_items([item("-5")])[1] is not None  # the older forms take no credits


def test_turnover_can_be_a_share_of_the_works_yearly_value() -> None:
    """Published for Est. 1540 of Amravati: Rs. 1,25,82,094 for a work of 300 days."""
    params: dict[str, Any] = {"percent_of_estimated_cost": 75, "turnover_years": 5}
    params["percent_of"] = "yearly_value"
    row = {"check": "average_turnover", "params": params}
    tokens = {"estimated_cost_number": "13788596", "time_limit": "300 Days"}
    facts = TenderFacts(Decimal(13788596), None, 10, completion_days=300)
    assert "(Rs. 12582094/-), in the last 5 years" in docx_build._asked(row, tokens)
    wanted = turnover_minimum(params, facts)  # what a bid is checked against
    assert wanted is not None and round(wanted) == 12582094
