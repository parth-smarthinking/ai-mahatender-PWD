"""Checks the amounts the AI read against the words it read them from.

The AI copies "2,37,30,46,119" from the page correctly and then writes it as the number
23730461119: one digit too many, ten times the amount. Code can see that. An amount is only
corrected if the words hold exactly one amount that differs in one digit, or that has the
"/-" or ".00" after it read as two more zeros (Rs. 14,61,38,179/- as 14613817900); an amount
written another way ("1.2 crore") is left alone.
"""

import re
from typing import Any

MIN_DIGITS = 5  # shorter numbers differ in one digit too easily
CORRECTED = "corrected_from"  # in the fact: the value as the AI gave it
_AMOUNT = re.compile(r"(?<![\d,.])\d{1,3}(?:,\d{2,3})*,\d{3}(?!\d|,\d)|(?<![\d,.])\d+(?![\d,])")


def _one_slip(a: str, b: str) -> bool:
    """One digit added, left out or changed, or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        wrong = [i for i in range(len(a)) if a[i] != b[i]]
        if len(wrong) == 1:
            return True
        return (
            len(wrong) == 2
            and wrong[1] == wrong[0] + 1
            and a[wrong[0]] == b[wrong[1]]
            and (a[wrong[1]] == b[wrong[0]])
        )
    longer, shorter = (a, b) if len(a) > len(b) else (b, a)
    return any(longer[:i] + longer[i + 1 :] == shorter for i in range(len(longer)))


def corrected(value: Any, quote: str | None) -> int | None:
    """The amount as it is written in the quote, if `value` is a slip of it; else None."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not quote:
        return None
    if value != int(value):
        return None
    given = str(int(value))
    written = {m.group().replace(",", "").lstrip("0") for m in _AMOUNT.finditer(quote)}
    if len(given) < MIN_DIGITS or given in written:
        return None
    near = {w for w in written if len(w) >= MIN_DIGITS and _one_slip(given, w)}
    if given.endswith("00") and given[:-2] in written and len(given) - 2 >= MIN_DIGITS:
        near.add(given[:-2])
    return int(near.pop()) if len(near) == 1 else None


def correct_amounts(extracted: dict[str, Any]) -> dict[str, Any]:
    """A reading with its slipped amounts corrected; the same object if there are none."""
    fields = dict(extracted.get("fields") or {})
    notes = []
    for name, fact in fields.items():
        value, quote = fact.get("value"), fact.get("quote")
        amount = name.endswith("_inr") or name.endswith("_by_fy")
        parts = value if isinstance(value, dict) else {None: value}
        right = {k: c for k, v in parts.items() if (c := corrected(v, quote)) is not None}
        if not amount or not right:
            continue
        fixed = {**parts, **right} if isinstance(value, dict) else right[None]
        fields[name] = {**fact, "value": fixed, CORRECTED: value}
        notes += [
            f"{name}{f' {k}' if k else ''}: read as {parts[k]}, corrected to {new} as written"
            for k, new in right.items()
        ]
    if not notes:
        return extracted
    return {**extracted, "fields": fields, "issues": [*(extracted.get("issues") or []), *notes]}
