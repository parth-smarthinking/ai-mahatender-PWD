"""The AI's second opinion in the bid check slipped on arithmetic: it read "Rs. 80,00,000" as
8,00,000 (B4, turnover) and called Rs. 42,00,000 below a Rs. 40,36,350 limit (B5, similar work),
so a rule's MET became UNCLEAR. Now amounts are also given as plain numbers, and where the rule
passes the AI gets the rule's result to check against the pages instead of redoing the sums."""

from typing import Any

from app.criteria.money import with_rupees
from app.criteria.rules import BidFacts, DocFacts
from app.modules.evaluation.bid_check import requirements_for
from tests.test_requirement_limits import TENDER, criterion

TURNOVER: dict[str, object] = {"percent_of_estimated_cost": 50, "turnover_years": 3}


def bidder(amounts: list[int]) -> BidFacts:
    rows = dict(zip(("2023-24", "2024-25", "2025-26"), amounts, strict=True))
    fields: dict[str, dict[str, Any]] = {
        "turnover_by_fy": {"value": rows, "page": 1, "quote": "Turnover", "confidence": 0.95},
        "firm_name": {"value": "Shree Sai", "page": 1, "quote": "Shree Sai", "confidence": 0.95},
    }
    certificate = DocFacts("d1", "ca.pdf", "turnover_ca_certificate", fields, read=True)
    return BidFacts("Shree Sai", None, [certificate])


def test_amounts_are_also_given_as_plain_numbers() -> None:
    assert with_rupees("Average Rs. 88,00,000 meets Rs. 67,27,250") == (
        "Average Rs. 88,00,000 (8800000) meets Rs. 67,27,250 (6727250)"
    )
    assert with_rupees("Rs. 1,34,54,500 and Rs. 2,500") == (
        "Rs. 1,34,54,500 (13454500) and Rs. 2,500 (2500)"
    )
    assert with_rupees("2023-24, 12 months, UDIN 26100004") == "2023-24, 12 months, UDIN 26100004"


def test_a_passing_rule_is_given_to_the_ai_to_check() -> None:
    c3 = criterion("average_turnover", TURNOVER)
    [asked] = requirements_for([c3], TENDER, bidder([8000000, 8800000, 9600000]), 0.6)
    assert "Code already passed this" in asked.detail
    assert "Do not redo the arithmetic" in asked.detail
    assert "8800000" in asked.detail  # the rule's average, as a plain number
    assert "Rs. 67,27,250 (6727250)" in asked.detail  # the limit too


def test_a_rule_that_does_not_pass_leaves_the_ai_to_judge_alone() -> None:
    c3 = criterion("average_turnover", TURNOVER)
    [failing] = requirements_for([c3], TENDER, bidder([1000000, 1000000, 1000000]), 0.6)
    [unread] = requirements_for([c3], TENDER, BidFacts("Shree Sai", None, []), 0.6)
    papers = criterion("required_documents", {"documents": ["solvency"]})
    [no_rule] = requirements_for([papers], TENDER, bidder([8000000, 8800000, 9600000]), 0.6)
    for asked in (failing, unread, no_rule):
        assert "Code already passed this" not in asked.detail
