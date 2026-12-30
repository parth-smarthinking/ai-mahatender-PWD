"""The estimate's items (Schedule B), typed by the officer row by row.

Divisions other than South Mumbai print the estimate inside the DTP: one row per item with
quantity, rate (in figures and in words), unit and amount, then the total. The officer types
description, quantity, unit and rate; code works out every amount, the words and the total,
so the printed arithmetic is always right. Nothing is filled in for the officer.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

MAX_ITEMS = 300
# What the form shows for each row (also sent to the screen with the template).
COLUMNS: list[dict[str, Any]] = [
    {"name": "description", "label": "Item of work", "type": "text", "required": True,
     "max_length": 6000},  # the longest item of a published BOQ has 3,133 letters
    {"name": "quantity", "label": "Quantity", "type": "number", "required": True},
    {"name": "unit", "label": "Unit", "type": "text", "required": True, "max_length": 12,
     "example": "Each"},
    {"name": "rate", "label": "Rate (Rs.)", "type": "amount", "required": True},
    {"name": "spec_code", "label": "Specification code (optional)", "type": "text",
     "required": False, "max_length": 40, "example": "WG-MA/BW Para no. 1.3"},
    {"name": "specification", "label": "Technical specification (optional)", "type": "text",
     "required": False, "max_length": 6000},
]  # fmt: skip

_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
    "nineteen",
]  # fmt: skip
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


@dataclass(frozen=True)
class Item:
    number: int
    description: str
    quantity: Decimal
    unit: str
    rate: Decimal
    spec_code: str
    specification: str

    @property
    def amount(self) -> Decimal:
        return (self.quantity * self.rate).quantize(Decimal("0.01"), ROUND_HALF_UP)


def _below_thousand(n: int) -> str:
    words = []
    if n >= 100:
        words.append(f"{_ONES[n // 100]} hundred")
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else ""))
    elif n:
        words.append(_ONES[n])
    return " ".join(words)


def _whole_words(whole: int, plural: bool = False) -> str:
    parts = []
    for size, name in ((10**7, "crore"), (10**5, "lakh"), (1000, "thousand")):
        if whole >= size:
            count = whole // size
            label = name + ("s" if plural and name != "thousand" and count > 1 else "")
            parts.append(f"{_below_thousand(count)} {label}")
            whole %= size
    if whole:
        parts.append(_below_thousand(whole))
    return " ".join(parts) or "zero"


def rate_words(rate: Decimal) -> str:
    """100.80 -> "Rs one hundred And eighty paisa only"; 20190 -> "Rs twenty thousand one
    hundred ninety Only" (the way the division's estimate software prints a rate)."""
    whole = int(abs(rate))
    paise = int((abs(rate) - whole) * 100)
    text = f"Rs {'minus ' if rate < 0 else ''}{_whole_words(whole)}"
    return f"{text} And {_below_thousand(paise)} paisa only" if paise else f"{text} Only"


def total_words(rupees: int) -> str:
    """7190211 -> "RUPEES SEVENTY-ONE LAKHS NINETY THOUSAND TWO HUNDRED ELEVEN ONLY"."""
    return f"RUPEES {_whole_words(rupees, plural=True).upper()} ONLY"


def figure(value: Decimal, places: int = 2) -> str:
    return f"{value:.{places}f}"


def total(items: list[Item]) -> Decimal:
    return sum((i.amount for i in items), Decimal("0"))


def rounded(amount: Decimal) -> int:
    return int(amount.quantize(Decimal("1"), ROUND_HALF_UP))


def _number(raw: Any, places: int, credit: bool = False) -> Decimal:
    value = Decimal(str(raw).replace(",", "").strip())
    if (
        not value.is_finite()
        or value == 0
        or (value < 0 and not credit)
        or abs(value) >= Decimal("1e10")
    ):
        raise InvalidOperation
    if value != value.quantize(Decimal(1).scaleb(-places)):
        raise InvalidOperation
    return value


def parse_items(raw: Any, *, credits: bool = False) -> tuple[list[Item], str | None]:
    """The rows as typed, checked. Returns (items, error); the error names the row. With
    `credits` a rate may be below 0: old material the contractor takes, off the total."""
    if not isinstance(raw, list) or not raw:
        return [], "Add at least one item"
    if len(raw) > MAX_ITEMS:
        return [], f"At most {MAX_ITEMS} items"
    items: list[Item] = []
    for index, row in enumerate(raw, start=1):
        if not isinstance(row, dict):
            return [], f"Item {index}: not a row"
        text = {k: " ".join(str(row.get(k) or "").split()) for k in
                ("description", "unit", "spec_code")}  # fmt: skip
        specification = str(row.get("specification") or "").strip()
        for column in COLUMNS:
            name = column["name"]
            value = specification if name == "specification" else text.get(name)
            if column["type"] != "text":
                continue
            if column["required"] and not value:
                return [], f"Item {index}: {column['label']} is missing"
            if value and len(value) > column["max_length"]:
                return [], f"Item {index}: {column['label']} is too long"
            try:
                (value or "").encode("latin-1")
            except UnicodeEncodeError:
                return [], f"Item {index}: use English (Latin) letters only"
        try:
            quantity = _number(row.get("quantity"), 3)
        except (InvalidOperation, ValueError):
            return [], f"Item {index}: quantity must be more than 0, with at most 3 decimals"
        try:
            rate = _number(row.get("rate"), 2, credits)
        except (InvalidOperation, ValueError):
            return [], f"Item {index}: rate must be more than 0, in rupees with at most 2 decimals"
        items.append(
            Item(index, text["description"], quantity, text["unit"], rate, text["spec_code"],
                 specification)
        )  # fmt: skip
    return items, None


# --- one Schedule B per kind of work --------------------------------------------------------


def parse_sub_works(raw: Any, work_types: list[str]) -> tuple[dict[str, list[Item]], str | None]:
    """The items of every kind of work ({work_type: rows}), in the order the works were picked.
    Returns (items by work, error); the error starts with the work's key and a colon."""
    if not isinstance(raw, dict) or not any(raw.values()):
        return {}, "Missing"
    if unknown := sorted(set(raw) - set(work_types)):
        return {}, f"{unknown[0]}: this kind of work is not part of the tender"
    works: dict[str, list[Item]] = {}
    for key in work_types:
        items, problem = parse_items(raw.get(key), credits=True)
        if problem:
            return {}, f"{key}: {problem}"
        works[key] = items
    if grand_total(works) < 1:
        return {}, "The credits are more than the rest: the total must be at least Rs. 1"
    return works, None


def grand_total(works: dict[str, list[Item]]) -> Decimal:
    return sum((total(items) for items in works.values()), Decimal("0"))
