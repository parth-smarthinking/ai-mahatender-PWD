"""Values code works out from the officer's facts: the amounts, the fee and the usual periods.

The rules were found in 43 published South Mumbai tenders; the numbers in them (percentages,
steps, slabs) are the division's own, in division.yaml. Each value comes with its rule in words,
for the officer, who may put another value in its place.
"""

import math
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any

from app.modules.drafting.documents.division import Period, WorkType
from app.modules.drafting.documents.items import grand_total, parse_sub_works, rounded
from app.modules.drafting.documents.template import Setup

NIL = "NIL"
_STEP = {"rupee": 1, "hundred": 100, "thousand": 1000}


@dataclass(frozen=True)
class Calculated:
    value: str
    rule: str


def _up(amount: Decimal, step: int) -> int:
    return int((amount / step).to_integral_value(ROUND_CEILING)) * step


def _emd(cost: int, percent: float, rounding: str) -> int:
    exact = cost * Decimal(str(percent)) / 100
    if rounding == "rupee":
        return int(exact.to_integral_value(ROUND_HALF_UP))
    # The paise are dropped first: 1% of 19,10,003 is 19,100, not 19,200.
    return _up(Decimal(math.floor(exact)), _STEP[rounding])


def _longest(periods: list[tuple[str, Period]]) -> tuple[str, Period]:
    return max(periods, key=lambda p: p[1].days)


def _period(works: list[WorkType], which: str, what: str) -> Calculated:
    setting = [w for w in works if w.sets_periods]
    periods = [(w.title, getattr(w, which)) for w in setting or works]
    title, longest = _longest(periods)
    rule = f"Usual {what} for {title}"
    if len(periods) > 1:
        rule += ", the longest of the works picked"
    return Calculated(longest.text if longest.value else NIL, rule)


def calculate(values: dict[str, Any], setup: Setup) -> dict[str, Calculated]:
    """What the rules give for these values. The amounts need a complete Schedule B; without
    one only the periods are known."""
    kinds = setup.work_types
    out = {
        "time_limit": _period(kinds, "time_limit", "time limit"),
        "defect_liability": _period(kinds, "defect_liability", "defect liability period"),
        "defect_liability_after": _period(
            kinds, "after_commissioning", "liability period after commissioning"
        ),
    }
    works, problem = parse_sub_works(values.get("items"), [w.key for w in setup.sub_works])
    if problem:
        return out
    cost = rounded(grand_total(works))
    money = setup.division.money_rules
    out["estimated_cost"] = Calculated(str(cost), "Total of Schedule B, rounded to the rupee")

    rounding = setup.office.emd_rounding
    step = {"rupee": "to the nearest rupee"}.get(rounding, f"up to the next Rs. {_STEP[rounding]}")
    out["emd"] = Calculated(
        str(_emd(cost, money.emd_percent, rounding)),
        f"{money.emd_percent:g}% of the estimated cost, {step}",
    )
    sd = money.security_deposit
    deposit = _up(cost * Decimal(str(sd.percent)) / 100, sd.round_up_to)
    out["security_deposit"] = Calculated(
        str(deposit),
        f"{sd.percent:g}% of the estimated cost, up to the next Rs. {sd.round_up_to}",
    )
    first = (deposit + 1) // 2
    out["sd_initial"] = Calculated(str(first), "Half of the security deposit, paid at the start")
    out["sd_from_bills"] = Calculated(
        str(deposit - first), "The other half, deducted from the running bills"
    )
    slab = next(s for s in money.tender_fee_slabs if s.upto is None or cost <= s.upto)
    fee = slab.fee * (100 + Decimal(str(money.gst_percent))) / 100
    out["tender_fee"] = Calculated(
        str(int(fee.to_integral_value(ROUND_HALF_UP))),
        f"Rs. {slab.fee} + {money.gst_percent:g}% GST for this estimated cost",
    )
    return out
