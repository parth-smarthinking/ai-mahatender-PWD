"""Shared helpers for criteria and evaluation."""

from zoneinfo import ZoneInfo

from app.criteria.checks import TenderFacts
from app.models import Tender

# Times are stored in UTC; the dates in tender rules are Indian dates. A bid closing at
# 02:00 IST on 15 Dec is 20:30 UTC on 14 Dec, so converting first matters.
IST = ZoneInfo("Asia/Kolkata")


def tender_facts(tender: Tender) -> TenderFacts:
    end = tender.bid_submission_end
    bid_end = end.astimezone(IST).date() if end else None
    # The period in days as the papers print it (paper_values.py), unless the months on the
    # tender say something else: a person may have changed them.
    months = tender.completion_months
    found = ((tender.details or {}).get("paper_values") or {}).get("days") or {}
    days = found.get("value")
    if days is not None and months is not None and abs(days - months * 30) > 15:
        days = None
    return TenderFacts(tender.estimated_cost, bid_end, months, end, days)
