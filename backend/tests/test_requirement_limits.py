"""The bid check tells the AI each criterion's limits for this tender
(app/modules/evaluation/bid_check.py).

Without them the AI saw only the formula ("estimated_cost * percent / 100"), guessed the
percentage and called a bidder with enough turnover "not met" (found by make ai-eval-pipeline,
bidder B4, criterion C3)."""

import uuid
from datetime import date
from decimal import Decimal

from app.criteria.checks import TenderFacts
from app.models import Criterion, CriterionMethod
from app.modules.evaluation.bid_check import DETAIL_CHARS, limits, requirement_for

TENDER = TenderFacts(Decimal("13454500"), date(2026, 12, 15), 12)


def criterion(check: str | None, params: dict[str, object] | None = None) -> Criterion:
    return Criterion(
        id=uuid.uuid4(),
        code="C",
        check=check,
        title="A requirement",
        method=CriterionMethod.RULE,
        params=params or {},
        evidence_doc_types=[],
        rule_text="mean(turnover of last 3 FY) >= estimated_cost * percent / 100",
        nit_evidence=None,
    )


def test_turnover_limit_is_given_in_rupees() -> None:
    c3 = criterion("average_turnover", {"percent_of_estimated_cost": 50, "turnover_years": 3})
    text = limits(c3, TENDER)
    assert "min average turnover: Rs. 67,27,250" in text
    assert "estimated cost Rs. 1,34,54,500" in text
    detail = requirement_for(c3, TENDER).detail
    # the figures come before the formula, so cutting a long text never drops them
    assert detail.index("Rs. 67,27,250") < detail.index("estimated_cost * percent")


def test_similar_work_limits_and_dates() -> None:
    c4 = criterion(
        "similar_works",
        {
            "similar_work_definition": "electrification of buildings",
            "one_work_percent": 40,
            "two_works_percent": 30,
            "three_works_percent": 20,
            "similar_work_lookback_years": 5,
        },
    )
    text = limits(c4, TENDER)
    for part in (
        "one work min: Rs. 53,81,800",
        "two works each min: Rs. 40,36,350",
        "three works each min: Rs. 26,90,900",
        "completed on or after: 15.12.2021",
    ):
        assert part in text


def test_no_limits_for_checks_without_figures_or_without_a_check() -> None:
    assert limits(criterion("pan"), TENDER) == ""
    assert limits(criterion(None), TENDER) == ""
    assert limits(criterion("required_documents"), TENDER) == ""


def test_bad_params_give_no_figures_instead_of_failing() -> None:
    assert limits(criterion("average_turnover", {}), TENDER) == ""  # percent missing


def test_requirement_is_keyed_by_the_criterion_id_and_capped() -> None:
    c = criterion("average_turnover", {"percent_of_estimated_cost": 50})
    c.rule_text = "x" * 2000
    requirement = requirement_for(c, TENDER)
    assert requirement.key == str(c.id)
    assert len(requirement.detail) == DETAIL_CHARS
    assert "Rs. 67,27,250" in requirement.detail
