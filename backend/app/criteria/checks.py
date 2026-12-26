"""The check catalogue: one entry per kind of criterion the backend knows how to evaluate.

Each check declares
- which parameters it accepts (so a typo like "percent_of_estimate_cost" is refused),
- which template defaults it uses (copied into the criterion so it is self-contained),
- how to turn its parameters into concrete limits for one tender ("thresholds"):
  50% of Rs. 1,34,54,500 -> Rs. 67,27,250.

Thresholds are calculated when asked, never stored: if the officer corrects the estimated
cost, every limit follows. Step 7 adds an `evaluate` function to each check.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

ParamKind = Literal["percent", "positive", "years", "text", "class", "money", "yes_no", "base"]
BASES = ("estimated_cost", "yearly_value")  # what a turnover percentage is a share of


@dataclass(frozen=True)
class TenderFacts:
    """The tender values that criteria depend on."""

    estimated_cost: Decimal
    bid_end: date | None
    completion_months: int | None
    closing_at: datetime | None = None
    completion_days: int | None = None  # if the tender gives its period in days

    @property
    def years(self) -> Decimal | None:
        """The completion period in years (N in the bid capacity)."""
        if self.completion_days:
            return Decimal(self.completion_days) / 365
        return Decimal(self.completion_months) / 12 if self.completion_months else None

    @property
    def yearly_value(self) -> Decimal | None:
        """The work's value in one year: Rs. 2,62,06,204 / 300 days x 365 = Rs. 3,18,84,215."""
        if self.years is None:
            return None
        return (self.estimated_cost / self.years).quantize(Decimal("0.01"))


@dataclass(frozen=True)
class Thresholds:
    values: dict[str, Any]
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Check:
    id: str
    description: str
    params: dict[str, ParamKind]
    thresholds: Callable[[dict[str, Any], TenderFacts], Thresholds]
    default_keys: tuple[str, ...] = ()
    # Also accepted; found by code (app/modules/checklists/paper_values.py), never asked of the AI
    by_code: dict[str, ParamKind] = field(default_factory=dict)


def share(amount: Decimal, percent: Any) -> Decimal:
    """percent % of amount, exact to the paisa."""
    return (amount * Decimal(str(percent)) / 100).quantize(Decimal("0.01"))


def years_before(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February in a non-leap year
        return day.replace(year=day.year - years, day=28)


def _valid_until(_: dict[str, Any], t: TenderFacts) -> Thresholds:
    if t.bid_end is None:
        return Thresholds({}, ["tender has no bid end date: validity can't be checked yet"])
    return Thresholds({"valid_on_or_after": t.bid_end})


def _registration(params: dict[str, Any], t: TenderFacts) -> Thresholds:
    base = _valid_until(params, t)
    return Thresholds(
        {"category": "Electrical", "required_class": params.get("required_class"), **base.values},
        base.warnings,
    )


def turnover_minimum(params: dict[str, Any], t: TenderFacts) -> Decimal | None:
    """The turnover a bidder needs. Some tenders ask for a share of the work's yearly value,
    not of its cost; None if the completion period for that is not known."""
    yearly = params.get("percent_of") == "yearly_value"
    base = t.yearly_value if yearly else t.estimated_cost
    return None if base is None else share(base, params["percent_of_estimated_cost"])


def _turnover(params: dict[str, Any], t: TenderFacts, years: int, name: str) -> Thresholds:
    values: dict[str, Any] = {"years": params.get("turnover_years", years)}
    minimum = turnover_minimum(params, t)
    if minimum is None:
        return Thresholds(values, ["tender has no completion period: no yearly value yet"])
    return Thresholds({**values, name: minimum})


def _average_turnover(params: dict[str, Any], t: TenderFacts) -> Thresholds:
    return _turnover(params, t, 3, "min_average_turnover_inr")


def _maximum_turnover(params: dict[str, Any], t: TenderFacts) -> Thresholds:
    return _turnover(params, t, 5, "min_turnover_in_one_year_inr")


def _similar_works(params: dict[str, Any], t: TenderFacts) -> Thresholds:
    values: dict[str, Any] = {
        "one_work_min_inr": share(t.estimated_cost, params["one_work_percent"]),
        "two_works_each_min_inr": share(t.estimated_cost, params["two_works_percent"]),
    }
    if params.get("three_works_percent") is not None:
        values["three_works_each_min_inr"] = share(t.estimated_cost, params["three_works_percent"])
    warnings = []
    lookback = int(params.get("similar_work_lookback_years", 5))
    if t.bid_end is None:
        warnings.append("tender has no bid end date: the look-back window can't be fixed yet")
    else:
        values["completed_on_or_after"] = years_before(t.bid_end, lookback)
    return Thresholds(values, warnings)


def _bid_capacity(params: dict[str, Any], t: TenderFacts) -> Thresholds:
    warnings = []
    values: dict[str, Any] = {"M": params["M"], "required_min_inr": t.estimated_cost}
    if t.years is None:
        warnings.append("tender has no completion period: N can't be calculated yet")
    else:
        values["N_years"] = round(float(t.years), 4)
    return Thresholds(values, warnings)


def _no_limits(_: dict[str, Any], __: TenderFacts) -> Thresholds:
    return Thresholds({})


def _verified_experience(params: dict[str, Any], tender: TenderFacts) -> Thresholds:
    values = {
        key: share(tender.estimated_cost, params[param])
        for param, key in (
            ("one_work_percent", "one_work_min_inr"),
            ("two_works_percent", "two_works_each_min_inr"),
            ("three_works_percent", "three_works_each_min_inr"),
        )
        if params.get(param) is not None
    }
    return Thresholds(values)


CHECKS: dict[str, Check] = {
    c.id: c
    for c in [
        Check(
            "licence_valid", "Electrical contractor licence valid on bid end date", {}, _valid_until
        ),
        Check(
            "pwd_registration",
            "PWD registration: Electrical category, class, validity",
            {"required_class": "class"},
            _registration,
        ),
        Check(
            "average_turnover",
            "Average turnover of the last N financial years",
            {"percent_of_estimated_cost": "percent", "turnover_years": "years"},
            _average_turnover,
            default_keys=("turnover_years",),
            by_code={"percent_of": "base"},
        ),
        Check(
            "maximum_turnover",
            "Highest yearly turnover within the last N financial years",
            {"percent_of_estimated_cost": "percent", "turnover_years": "years"},
            _maximum_turnover,
            by_code={"percent_of": "base"},
        ),
        Check(
            "similar_works",
            "Similar works: 1, 2 or 3 works above a share of the estimate",
            {
                "similar_work_definition": "text",
                "one_work_percent": "percent",
                "two_works_percent": "percent",
                "three_works_percent": "percent",
                "similar_work_lookback_years": "years",
            },
            _similar_works,
            default_keys=("similar_work_lookback_years",),
        ),
        Check(
            "bid_capacity",
            "Bid capacity M x A x N - B at least the estimated cost",
            {"M": "positive"},
            _bid_capacity,
        ),
        Check("gst_registration", "GSTIN valid and its PAN matches the bidder", {}, _no_limits),
        Check("pan", "PAN present, valid format, name matches the bidder", {}, _no_limits),
        Check("required_documents", "Required technical documents", {}, _no_limits),
        Check(
            "tender_fee",
            "Tender fee",
            {"required_amount": "money", "payment_deadline": "text"},
            _no_limits,
        ),
        Check(
            "earnest_money",
            "Earnest money or exemption",
            {"required_amount": "money", "exemption_allowed": "yes_no", "payment_deadline": "text"},
            _no_limits,
        ),
        Check(
            "verified_experience",
            "Officer-confirmed similar work",
            {
                "similar_work_definition": "text",
                "one_work_percent": "percent",
                "two_works_percent": "percent",
                "three_works_percent": "percent",
                "similar_work_lookback_years": "years",
            },
            _verified_experience,
        ),
        Check(
            "supervisor_certificate",
            "Electrical supervisor certificate valid on bid end date",
            {},
            _valid_until,
        ),
    ]
}

_TEMPLATE_DEFAULT_NAMES = {
    "turnover_years": "turnover_years",
    "similar_work_lookback_years": "similar_work_lookback_years",
}


def normalize_class(value: Any) -> str | None:
    """PWD class as a single letter: "Class A", "class-a", " A " -> "A". None if not A-D."""
    letter = str(value).strip().upper().removeprefix("CLASS").strip(" -:")
    return letter if letter in ("A", "B", "C", "D") else None


def validate_params(check_id: str | None, params: dict[str, Any]) -> list[str]:
    """Problems with a criterion's parameters, as messages for the officer. [] = fine."""
    if check_id is None:
        return []  # custom criterion: free-form notes allowed
    check = CHECKS.get(check_id)
    if check is None:
        return [f"unknown check '{check_id}'"]
    kinds = {**check.params, **check.by_code}
    problems = [f"unknown parameter '{k}'" for k in params if k not in kinds]
    for key, kind in kinds.items():
        value = params.get(key)
        if value is None:
            continue
        if kind in ("percent", "positive", "years", "money"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                problems.append(f"'{key}' must be a number")
            elif kind == "percent" and not 0 < value <= 100:
                problems.append(f"'{key}' must be between 0 and 100")
            elif kind in ("positive", "years") and value <= 0:
                problems.append(f"'{key}' must be more than 0")
            elif kind == "money" and not 0 <= value <= 99999999999999.99:
                problems.append(f"'{key}' must be a valid nonnegative amount")
            elif kind == "years" and (not 1 <= value <= 100 or int(value) != value):
                problems.append(f"'{key}' must be a whole number of years up to 100")
        elif kind == "base":
            if value not in BASES:
                problems.append(f"'{key}' must be one of {', '.join(BASES)}")
        elif kind == "yes_no":
            if value not in ("yes", "no"):
                problems.append(f"'{key}' must be yes or no")
        elif not isinstance(value, str) or not value.strip():
            problems.append(f"'{key}' must be text")
        elif kind == "class" and normalize_class(value) != value:
            problems.append(f"'{key}' must be one of A, B, C, D")
    required = {
        "average_turnover": ("percent_of_estimated_cost",),
        "maximum_turnover": ("percent_of_estimated_cost",),
        "similar_works": ("one_work_percent", "two_works_percent"),
        "bid_capacity": ("M",),
    }
    problems.extend(
        f"'{key}' is required" for key in required.get(check_id, ()) if params.get(key) is None
    )
    if deadline := params.get("payment_deadline"):
        try:
            if datetime.fromisoformat(str(deadline)).utcoffset() is None:
                raise ValueError
        except ValueError:
            problems.append("'payment_deadline' must be an ISO date and time with a time zone")
    return problems
