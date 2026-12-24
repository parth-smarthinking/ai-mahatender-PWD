"""Amounts in words the way Indian papers print them: "Rs. 7,82,88,775/-", "313.15 Lakhs",
"17.6 crore". Used to give the AI plain rupees, and to check a comparison it made."""

import re
from decimal import Decimal

_UNITS = {"l": 100_000, "c": 10_000_000}
AMOUNT = re.compile(
    r"(?<![\d,/-])(?<!\d\.)(?:(?:rs\.?|inr|₹)\s*)?(\d[\d,]*(?:\.\d+)?)(?:\s*/-)?"
    r"(?:\s*(lakhs?|lacs?|lakhas?|crores?|cr)\b)?(?![\d%]|/\d)",
    re.IGNORECASE,
)
SMALLEST = 10_000  # smaller numbers are pages, years, days or quantities

# "<amount> ... below ... <amount>": the first must be the smaller one
_LESS = r"below|less than|lower than|smaller than|short of|under the|does not (?:meet|reach)"
_MORE = r"exceeds?|above|more than|greater than|higher than"
_COMPARED = re.compile(rf"\b(?:(?P<less>{_LESS})|(?P<more>{_MORE}))\b", re.IGNORECASE)
REACH = 90  # letters between an amount and the word that compares it


def amount(match: re.Match[str]) -> Decimal:
    number = Decimal(match[1].replace(",", ""))
    return number * _UNITS[match[2][0].lower()] if match[2] else number


def with_rupees(text: str) -> str:
    """'313.15 Lakhs' -> '313.15 Lakhs (31315000)'; 'Rs. 67,27,250' -> 'Rs. 67,27,250
    (6727250)': the AI misreads lakh, crore and Indian digit grouping when it compares."""

    def plain(m: re.Match[str]) -> str:
        value = amount(m)
        if not (m[2] or "," in m[1]):  # a year, a page or an ID number stays as it is
            return m.group(0)
        return f"{m.group(0)} ({value.quantize(Decimal(1))})"

    return AMOUNT.sub(plain, text)


def wrong_comparison(text: str) -> str | None:
    """ "Rs 138613877, which is below the Rs 313.15 lakh minimum" is not true: the words of the
    comparison, or None if every comparison of two amounts in the text is right."""
    amounts = [(m.start(), m.end(), amount(m)) for m in AMOUNT.finditer(text)]
    amounts = [a for a in amounts if a[2] >= SMALLEST]
    for word in _COMPARED.finditer(text):
        negated = re.search(r"\b(?:not|never|nor)\s+$", text[: word.start()], re.IGNORECASE)
        sentence = max(text.rfind(". ", 0, word.start()), text.rfind("; ", 0, word.start()))
        before = [a for a in amounts if max(sentence, word.start() - REACH) <= a[1] <= word.start()]
        after = [a for a in amounts if word.end() <= a[0] <= word.end() + REACH]
        if negated or not before or not after:
            continue
        first, second = before[-1], after[0]
        if re.search(r"[.;]\s", text[word.end() : second[0]].replace("Rs. ", "")):
            continue
        less = word["less"] is not None
        if (less and first[2] >= second[2]) or (not less and first[2] < second[2]):
            return " ".join(text[first[0] : second[1]].split())
    return None
