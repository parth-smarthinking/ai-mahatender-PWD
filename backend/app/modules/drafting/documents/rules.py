"""Values code works out from the officer's facts: the amounts, the fee and the usual periods.

The rules were found in the published tenders of each division; the numbers in them (percentages,
steps, slabs) are the division's own, in division.yaml. Each value comes with its rule in words,
for the officer, who may put another value in its place.
"""

import math
import re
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
    setting = [w for w in works if w.sets_periods] or [w for w in works if not w.in_second_period]
    periods = [(w.title, getattr(w, which)) for w in setting or works]
    title, longest = _longest(periods)
    rule = f"Usual {what} for {title}"
    if len(periods) > 1:
        rule += ", the longest of the works picked"
    return Calculated(longest.text if longest.value else NIL, rule)


def _months(text: Any) -> int | None:
    """ "120 Days" -> 4, "1 Year" -> 12; None for anything else."""
    found = re.fullmatch(r"(\d{1,3}) (Day|Month|Year)s?", str(text or "").strip())
    if not found:
        return None
    number = int(found[1])
    return {"Day": round(number / 30), "Month": number, "Year": number * 12}[found[2]]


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
    if name := setup.format.time_limit_added_to:
        # The officer's own time limit counts, if they gave one
        limit = _months(values.get("time_limit") or out["time_limit"].value)
        usual = _months(out[name].value)
        if limit is not None and usual:
            out[name] = Calculated(
                f"{usual + limit} Months", f"{out[name].rule}, with the time limit added"
            )
    works, problem = parse_sub_works(values.get("items"), [w.key for w in setup.sub_works])
    if problem:
        return out
    cost = rounded(grand_total(works))
    money = setup.division.money_rules
    out["estimated_cost"] = Calculated(str(cost), "Total of Schedule B, rounded to the rupee")

    rounding = setup.office.emd_rounding
    step = {"rupee": "to the nearest rupee"}.get(rounding, f"up to the next Rs. {_STEP[rounding]}")
    emd = _emd(cost, money.emd_percent, rounding)
    out["emd"] = Calculated(
        str(emd),
        f"{money.emd_percent:g}% of the estimated cost, {step}",
    )
    sd = money.security_deposit
    base, of = (emd, "earnest money") if sd.of == "emd" else (cost, "estimated cost")
    deposit = _up(base * Decimal(str(sd.percent)) / 100, sd.round_up_to)
    rule = f"{sd.percent:g}% of the {of}, up to the next Rs. {sd.round_up_to}"
    if sd.of == "emd" and sd.percent == 200:
        rule = "Twice the earnest money, about 2% of the estimated cost"
    out["security_deposit"] = Calculated(str(deposit), rule)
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
