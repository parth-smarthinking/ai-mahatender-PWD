"""Check the officer's values and turn them into the exact text the documents print.

Code does all formatting and arithmetic (Indian digit grouping, amounts in words, dates), so
the same value reads the same in the DTP, the notice and the BOQ. Nothing here invents a value:
a missing field is reported, never filled.
"""

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

from app.tender_docs.items import parse_items, rounded, total
from app.tender_docs.template import TenderTemplate

IST = ZoneInfo("Asia/Kolkata")

_ONES = [
    "Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
    "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen",
    "Nineteen",
]  # fmt: skip
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


# --- formatting ----------------------------------------------------------------------------


def parse_amount(raw: Any) -> Decimal:
    value = Decimal(str(raw).replace(",", "").strip())
    if not value.is_finite():
        raise InvalidOperation
    return value


def indian(amount: Decimal) -> str:
    """3500604 -> "35,00,604"; 1234.5 -> "1,234.50" (Indian grouping: 3 digits, then 2s)."""
    whole = int(amount)
    paise = int((amount - whole) * 100)
    digits = str(whole)
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    text = ",".join([*groups, tail]) if groups else tail
    return f"{text}.{paise:02d}" if paise else text


def _below_thousand(n: int) -> str:
    words = []
    if n >= 100:
        words.append(f"{_ONES[n // 100]} Hundred")
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10] + (f" {_ONES[n % 10]}" if n % 10 else ""))
    elif n:
        words.append(_ONES[n])
    return " ".join(words)


def in_words(amount: Decimal) -> str:
    """35100 -> "Thirty Five Thousand One Hundred Only" (crore / lakh / thousand)."""
    whole = int(amount)
    paise = int((amount - whole) * 100)
    parts = []
    for size, name in ((10**7, "Crore"), (10**5, "Lakh"), (1000, "Thousand")):
        if whole >= size:
            parts.append(f"{_below_thousand(whole // size)} {name}")
            whole %= size
    if whole:
        parts.append(_below_thousand(whole))
    text = " ".join(parts) or "Zero"
    if paise:
        text += f" and {_below_thousand(paise)} Paise"
    return f"{text} Only"


def parse_datetime(raw: Any) -> datetime:
    value = datetime.fromisoformat(str(raw).strip())
    # A time without a zone is what the officer meant locally: India.
    return value if value.tzinfo else value.replace(tzinfo=IST)


_PERIOD = re.compile(r"^\s*(\d{1,3})\s*(day|month|year)s?\s*$", re.IGNORECASE)


def tidy(name: str, value: str) -> str:
    """Formatting only, never a new value: "4 months" -> "4 Months"."""
    value = re.sub(r"\s+", " ", value).strip()
    if name == "completion_period" and (m := _PERIOD.match(value)):
        count = int(m.group(1))
        return f"{count} {m.group(2).capitalize()}{'' if count == 1 else 's'}"
    return value


def work_title(values: dict[str, Any]) -> str:
    return f"Est. No. {values['estimate_no']} : {values['name_of_work']}"


AMOUNTS = ("estimated_cost", "emd", "security_deposit", "sd_initial", "sd_from_bills",
           "tender_fee", "similar_work_amount", "qualify_one", "qualify_two",
           "qualify_three")  # fmt: skip


def printable(values: dict[str, Any]) -> dict[str, str]:
    """Every token a slot's text can use, e.g. {"estimated_cost": "35,00,604", ...}.
    Each amount has several printed forms, because divisions print them differently:
    35,00,604 (Indian) / 3500604 (plain) / 3500604.00 (2dp) / words."""
    out: dict[str, str] = {
        k: str(v) for k, v in values.items() if v not in (None, "") and not isinstance(v, list)
    }
    for name in AMOUNTS:
        if values.get(name) not in (None, ""):
            try:
                amount = parse_amount(values[name])
            except InvalidOperation:
                continue  # a text field in this template (e.g. "500/- + GST")
            out[name] = indian(amount)
            out[f"{name}_words"] = in_words(amount)
            out[f"{name}_number"] = str(amount)
            out[f"{name}_2dp"] = f"{amount:.2f}"
            out[f"{name}_words_bare"] = out[f"{name}_words"].removesuffix(" Only")
            out[f"{name}_plain"] = f"{amount:.2f}".removesuffix(".00")
    year = str(values.get("financial_year") or "")
    if re.fullmatch(r"20\d{2}-\d{2}", year):
        long = f"{year[:4]}-{year[:2]}{year[5:]}"  # 2026-27 -> 2026-2027
        out["financial_year_long"] = long
        out["financial_year_spaced"] = long.replace("-", " - ")
        out["financial_year_dot"] = year.replace("-", ".")  # 2026.27
    months = str(values.get("completion_months") or "")
    if months.isdigit():
        out["completion_days"] = str(int(months) * 30)  # the division prints 6 months as 180 Days
        out["completion_months_2"] = f"{int(months):02d}"
        out["completion_months"] = str(int(months))
        defect = str(values.get("defect_liability_months") or "")
        if defect.isdigit():
            # clause 20: liability runs for the work period plus the period after commissioning
            out["defect_total_months"] = str(int(defect) + int(months))
    for name in ("bid_start", "bid_end", "download_end", "opening_at", "financial_opening_at"):
        if values.get(name) not in (None, ""):
            moment = parse_datetime(values[name]).astimezone(IST)
            stem = name.removesuffix("_at")  # opening_at -> opening_date, opening_time
            out[f"{stem}_date"] = moment.strftime("%d.%m.%Y")
            out[f"{stem}_time"] = moment.strftime("%H:%M hrs")
            out[f"{stem}_stamp"] = moment.strftime("%d.%m.%Y@%I.%M %p")  # 25.11.2026@10.00 AM
            out[f"{stem}_slash"] = moment.strftime("%d/%m/%Y@%I.%M %p")  # 25/11/2026@10.00 AM
            out[f"{stem}_dots"] = moment.strftime("%d.%m.%Y @ %I.%M %p").lower()  # .. @ 10.00 am
            out[f"{stem}_hhmm"] = moment.strftime("%H.%M")  # 17.00 (24-hour)
    if values.get("estimate_no") and values.get("name_of_work"):
        out["work_title"] = work_title(values)
    if values.get("name_of_work"):
        out["name_of_work_upper"] = str(values["name_of_work"]).upper()
        out["name_of_work_bare"] = str(values["name_of_work"]).rstrip(" .")
    for name in ("completion_days", "completion_months"):  # 300 -> "Three Hundred"
        if str(values.get(name) or "").isdigit():
            out[f"{name}_words"] = in_words(Decimal(values[name])).removesuffix(" Only")
    period = re.fullmatch(r"(\d{1,3}) (Days?|Months?)", str(values.get("completion_period") or ""))
    if period:  # "365 Days" -> "Three Hundred Sixty Five days"
        number_words = in_words(Decimal(period[1])).removesuffix(" Only")
        out["completion_words"] = f"{number_words} {period[2].lower()}"
    if str(values.get("notice_no") or "").isdigit():
        out["notice_no_3"] = f"{int(values['notice_no']):03d}"  # 35 -> 035
    work = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{1,2})\s*", str(values.get("work_sr_no") or ""))
    if work:  # "3 / 7": the 3rd work of a notice with 7 works -> notice "24.03"
        out["work_sr_no"] = f"{int(work[1])} / {int(work[2])}"
        out["work_index"] = f"{int(work[1]):02d}"
    out.setdefault("boq_item_code", "")
    return out


# --- checking ------------------------------------------------------------------------------


def _latin1(text: str) -> bool:
    try:
        text.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


def check_values(
    template: TenderTemplate, values: dict[str, Any], now: datetime | None = None
) -> tuple[dict[str, str], list[dict[str, str]]]:
    """(errors by field, warnings). Errors block generating; warnings need a look only."""
    errors: dict[str, str] = {}
    warnings: list[dict[str, str]] = []
    parsed: dict[str, Any] = {}

    for f in template.fields:
        raw = values.get(f.name)
        if f.type == "items":
            if raw in (None, "", []):
                if f.required:
                    errors[f.name] = "Missing"
            else:
                _, problem = parse_items(raw)
                if problem:
                    errors[f.name] = problem
            continue
        if raw is None or str(raw).strip() == "":
            if f.required:
                errors[f.name] = "Missing"
            continue
        text = str(raw).strip()
        if f.type == "text":
            if not _latin1(text):
                # The printed templates and the NIC BOQ use English fonts only. Name the words
                # that can't be printed (often a Marathi word typed by mistake), so the fix is
                # clear.
                bad = [w for w in text.split() if not _latin1(w)]
                shown = ", ".join(f'"{w}"' for w in dict.fromkeys(bad))
                errors[f.name] = (
                    f"Remove {shown}: the printed tender uses English letters, numbers and"
                    " punctuation only"
                )
            elif f.max_length and len(text) > f.max_length:
                errors[f.name] = f"Too long: {len(text)} characters, at most {f.max_length}"
            elif f.pattern and not re.fullmatch(f.pattern, text):
                hint = f" (for example: {f.example})" if f.example else ""
                errors[f.name] = f"Not in the expected form{hint}"
            elif f.name == "estimate_no" and (old := [s for s in template.old_tender if s in text]):
                # generate() would refuse the finished documents for it; say so in the form.
                errors[f.name] = (
                    f'"{old[0]}" is from the old tender. Enter your own estimate number.'
                )
        elif f.type == "amount":
            try:
                amount = parse_amount(text)
            except InvalidOperation:
                errors[f.name] = "Not an amount"
                continue
            if (
                amount <= 0
                or amount >= Decimal("1e11")
                or amount != amount.quantize(Decimal("0.01"))
            ):
                errors[f.name] = "Must be more than 0, in rupees with at most 2 decimals"
            else:
                parsed[f.name] = amount
        elif f.type == "datetime":
            try:
                parsed[f.name] = parse_datetime(text)
            except ValueError:
                errors[f.name] = "Not a date and time"

    cost = parsed.get("estimated_cost")
    for name in ("emd", "security_deposit"):
        if cost and name in parsed and parsed[name] >= cost:
            errors[name] = f"Must be less than the estimated cost (Rs. {indian(cost)})"
    sd = parsed.get("security_deposit")
    for name in ("sd_initial", "sd_from_bills"):
        if sd and name in parsed and parsed[name] > sd:
            errors[name] = f"Can't be more than the security deposit (Rs. {indian(sd)})"

    start, end, opening = parsed.get("bid_start"), parsed.get("bid_end"), parsed.get("opening_at")
    if start and end and end <= start:
        errors["bid_end"] = "Must be after the bid submission start"
    if end and opening and opening < end:
        errors["opening_at"] = "Must not be before the bid submission end"
    now = now or datetime.now(IST)
    if end and end < now:
        warnings.append({"field": "bid_end", "message": "The bid submission end is in the past."})

    room = template.title_room
    if room and values.get("estimate_no") and values.get("name_of_work"):
        title = work_title(values)
        if len(title) > room and "name_of_work" not in errors:
            errors["name_of_work"] = (
                f"Estimate number + name of work is {len(title)} characters; the BOQ has room "
                f"for {room}. Please shorten it."
            )

    # Items: the amount put to tender is the Schedule B total, rounded to the rupee.
    items_field = next((f for f in template.fields if f.type == "items"), None)
    if items_field and items_field.name not in errors and values.get(items_field.name):
        items, _ = parse_items(values[items_field.name])
        expected = rounded(total(items))
        if cost and cost != expected and "estimated_cost" not in errors:
            errors["estimated_cost"] = (
                f"Must equal the Schedule B total, rounded: Rs. {indian(Decimal(expected))}"
            )

    return errors, warnings
