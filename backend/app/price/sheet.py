"""The price sheet of one tender, kept in `tenders.details["price"]` (no table of its own):

    items   the BOQ items (from the first priced BOQ uploaded; every other must match them)
    bids    per bid: the rate for each item, the total, which file and who uploaded it
    ranked  once the officer ranks: L1, L2, ... by total, who and when (prices are then locked)

Amount = quantity x rate, rounded to paise; a bidder's total is the sum of the amounts.
Equal totals share a rank ("L1 (tie)"), and the next total gets the next rank.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.price.boq_sheet import BoqError, BoqRow

PAISE = Decimal("0.01")
KEY = "price"


def _dec(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _str(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def amount(qty: Decimal, rate: Decimal) -> Decimal:
    return (qty * rate).quantize(PAISE, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Item:
    sl: str
    description: str
    qty: Decimal | None
    unit: str
    estimated_rate: Decimal | None


@dataclass(frozen=True)
class Rank:
    bid_id: str
    rank: int
    tie: bool
    total: Decimal

    @property
    def label(self) -> str:
        return f"L{self.rank} (tie)" if self.tie else f"L{self.rank}"


def state(details: dict[str, Any] | None) -> dict[str, Any]:
    """The tender's price sheet (a copy: change it, then save it with `saved`)."""
    price = dict((details or {}).get(KEY) or {})
    price.setdefault("items", [])
    price["bids"] = dict(price.get("bids") or {})
    return price


def saved(details: dict[str, Any] | None, price: dict[str, Any]) -> dict[str, Any]:
    """New tender details with this price sheet (a new dict, so the JSONB change is seen)."""
    return {**(details or {}), KEY: price}


def items_of(price: dict[str, Any]) -> list[Item]:
    return [
        Item(i["sl"], i["description"], _dec(i["qty"]), i["unit"], _dec(i["estimated_rate"]))
        for i in price["items"]
    ]


def rates_of(price: dict[str, Any], bid_id: str) -> list[Decimal | None]:
    entry = price["bids"].get(bid_id)
    return [_dec(r) for r in entry["rates"]] if entry else []


def _same_sl(a: str, b: str) -> bool:
    try:
        return Decimal(a) == Decimal(b)
    except ArithmeticError:
        return a.strip() == b.strip()


def take_boq(price: dict[str, Any], rows: list[BoqRow]) -> tuple[list[str | None], Decimal]:
    """The rates of a priced BOQ, checked against the tender's items (which the first BOQ
    sets). Returns (rates as stored, total). Raises BoqError with a plain message."""
    if not price["items"]:
        price["items"] = [
            {
                "sl": r.sl,
                "description": r.description,
                "qty": _str(r.qty),
                "unit": r.unit,
                "estimated_rate": _str(r.estimated_rate),
            }
            for r in rows
        ]
    items = items_of(price)
    if len(rows) != len(items):
        raise BoqError(
            f"This BOQ has {len(rows)} items but the tender's BOQ has {len(items)}: "
            "upload this bidder's priced BOQ of this tender"
        )
    rates: list[str | None] = []
    total = Decimal(0)
    missing: list[str] = []
    for item, row in zip(items, rows, strict=True):
        if not _same_sl(item.sl, row.sl) or item.qty != row.qty:
            raise BoqError(
                f"Item {row.sl} does not match the tender's BOQ (item {item.sl}, quantity "
                f"{item.qty or '-'}): upload this bidder's priced BOQ of this tender"
            )
        if item.qty is None:
            rates.append(None)
            continue
        if row.rate is None:
            missing.append(row.sl)
            rates.append(None)
            continue
        if row.rate < 0:
            raise BoqError(f"Item {row.sl} has a negative rate")
        rates.append(str(row.rate))
        total += amount(item.qty, row.rate)
    if missing:
        shown = ", ".join(missing[:10]) + (" ..." if len(missing) > 10 else "")
        raise BoqError(f"No rate for item(s) {shown}: is this the priced BOQ?")
    if total <= 0:
        raise BoqError("All rates are zero: is this the priced BOQ?")
    return rates, total


def rank(totals: dict[str, Decimal]) -> list[Rank]:
    """Lowest total first; equal totals share a rank."""
    order = sorted(totals.items(), key=lambda kv: (kv[1], kv[0]))
    counts: dict[Decimal, int] = {}
    for _, total in order:
        counts[total] = counts.get(total, 0) + 1
    ranks: list[Rank] = []
    current, previous = 0, None
    for bid_id, total in order:
        if total != previous:
            current += 1
            previous = total
        ranks.append(Rank(bid_id, current, counts[total] > 1, total))
    return ranks


def ranked_of(price: dict[str, Any]) -> list[Rank]:
    ranked = price.get("ranked")
    if not ranked:
        return []
    return [Rank(r["bid_id"], r["rank"], r["tie"], Decimal(r["total"])) for r in ranked["order"]]


def ranked_entry(ranks: list[Rank], by: str) -> dict[str, Any]:
    return {
        "at": datetime.now(UTC).isoformat(),
        "by": by,
        "order": [
            {"bid_id": r.bid_id, "rank": r.rank, "tie": r.tie, "total": str(r.total)} for r in ranks
        ],
    }
