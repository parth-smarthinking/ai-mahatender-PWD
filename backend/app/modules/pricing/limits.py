"""How a price compares with the estimated cost. The limit is the criteria template's."""

from decimal import ROUND_HALF_UP, Decimal

from app.criteria.template import load_template

LOW_PRICE = "abnormally_low_below_estimate_pct"  # in domain/criteria_template_*.yaml


def low_percent(work_category: str) -> Decimal | None:
    """A price more than this many percent below the estimate is unusually low."""
    template = load_template(work_category)
    percent = template.defaults.get(LOW_PRICE) if template else None
    return None if percent is None else Decimal(str(percent))


def percent_of(total: Decimal, estimate: Decimal | None) -> Decimal | None:
    """Against the estimate, with one decimal: -12.1 = 12.1% below it."""
    if not estimate or estimate < 0:
        return None
    return ((total / estimate - 1) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def unusually_low(total: Decimal, estimate: Decimal, percent: Decimal | None) -> bool:
    return percent is not None and total < estimate * (1 - percent / 100)
