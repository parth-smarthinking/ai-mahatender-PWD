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

from app.criteria.checks import CHECKS, validate_params
from app.modules.drafting.documents.items import (
    grand_total,
    parse_items,
    parse_sub_works,
    rounded,
    total,
)
from app.modules.drafting.documents.rules import calculate
from app.modules.drafting.documents.template import FieldDef, Setup, TenderTemplate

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


_PERIODS = ("completion_period", "time_limit", "defect_liability", "defect_liability_after")


def tidy(name: str, value: str) -> str:
    """Formatting only, never a new value: "4 months" -> "4 Months"."""
    value = re.sub(r"\s+", " ", value).strip()
    if name in _PERIODS and (m := _PERIOD.match(value)):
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
        k: str(v)
        for k, v in values.items()
        if v not in (None, "") and not isinstance(v, list | dict)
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


# The other forms `printable` gives a value, by the type of its field.
_AMOUNT_FORMS = ("words", "number", "2dp", "words_bare", "plain")
_MOMENT_FORMS = ("date", "time", "stamp", "slash", "dots", "hhmm")
_YEAR_FORMS = ("long", "spaced", "dot")
_OFFICE = ("division_title", "office_name", "office_signature", "office_site_area",
           "tender_fee_wording", "call_text", "notice_no_3", "time_limit_words",
           "time_limit_months", "last_five_years", "works", "registration",
           "registration_column", "bidders", "also_asked", "periods", "periods_after")  # fmt: skip


NOT_APPLICABLE = "Not Applicable"
# 1.2.1 and 1.2.2 of a DTP whose conference is held. CONFIRM: no such DTP was seen
_MEETING_RULES = (
    "The pre-tender conference will be held on the date, at the time and place stated above. "
    "Tenderers may attend it and ask for clarification of the tender.",
    "The clarifications and additional facilities given after the conference, if any, will be "
    "published on the portal https://mahatenders.gov.in and will form part of the tender.",
)
_MEETING = re.compile(r"(\d{2})\.(\d{2})\.(\d{4}) at (\d{2})\.(\d{2}) Hours, .*\w.*")


def meeting_start(text: str) -> datetime | None:
    """When a meeting written as "05.01.2027 at 11.00 Hours, <place>" starts."""
    if not (found := _MEETING.fullmatch(text)):
        return None
    day, month, year, hour, minute = map(int, found.groups())
    try:
        return datetime(year, month, day, hour, minute, tzinfo=IST)
    except ValueError:
        return None


# How the list of papers names the class, until the tender's own class is put there
CLASS_ASKED = "the class asked for in the tender notice"


def class_wanted(values: dict[str, Any]) -> str:
    """B-1 -> "Class B-1 & above"; empty if this tender's class is not such a short name."""
    chosen = str(values.get("class_of_contractor") or "").strip()
    return f"Class {chosen} & above" if re.fullmatch(r"[A-E](-[0-9])?", chosen) else ""


def setup_tokens(setup: Setup, values: dict[str, Any]) -> dict[str, str]:
    """`printable` for a composed template: amounts the way the office writes them, and the
    office's own names."""
    out = printable(values)
    office = setup.office
    if office.money_style == "plain":
        for name in AMOUNTS:
            if f"{name}_plain" in out:
                out[name] = out[f"{name}_plain"]
    if meeting := out.get("prebid"):
        held = meeting.lower() != NOT_APPLICABLE.lower()
        for n, rule in enumerate(_MEETING_RULES, start=1):
            out[f"prebid_rule_{n}"] = rule if held else "Not applicable"
    out["division_title"] = setup.division.title
    out["office_name"] = office.name
    out["office_signature"] = office.signature
    out["office_site_area"] = office.site_area
    if fee := out.get("tender_fee_plain"):
        gst = 100 + Decimal(str(setup.division.money_rules.gst_percent))
        base = (Decimal(fee) * 100 / gst).quantize(Decimal("0.01"))
        out["tender_fee_wording"] = office.fee_wording.format(
            fee=fee, fee_base=f"{base:.2f}".removesuffix(".00")
        )
    period = re.fullmatch(r"(\d{1,3}) (Day|Month|Year)s?", str(values.get("time_limit") or ""))
    if period:  # "120 Days": "One Hundred Twenty Days" and "4 Months"
        number = int(period[1])
        out["time_limit_words"] = (
            f"{in_words(Decimal(number)).removesuffix(' Only')} {period[0].split()[1]}"
        )
        months = {"Day": round(number / 30), "Month": number, "Year": number * 12}[period[2]]
        out["time_limit_months"] = f"{months} Month{'' if months == 1 else 's'}"
    if re.fullmatch(r"20\d{2}-\d{2}", year := str(values.get("financial_year") or "")):
        first = int(year[:4]) - 5  # the years a bidder can have accounts of
        out["last_five_years"] = ", ".join(
            f"{y}-{(y + 1) % 100:02d}" for y in range(first, first + 5)
        )
    out["works"] = setup.work_names
    out |= _registration(setup, str(values.get("class_of_contractor") or ""))
    out |= _periods(setup, values)
    call = str(values.get("call_no") or "1")
    suffix = {"2": "nd", "3": "rd"}.get(call, "th")
    out["call_text"] = "" if call == "1" else f" ({call}{suffix} Call)"
    return out


def _periods(setup: Setup, values: dict[str, Any]) -> dict[str, str]:
    """The liability periods as clause 20 names them: "12 Months for Lift, 36 Months for LED
    Fitting", from completion and after commissioning."""
    second = setup.format.second_period
    main = [w for w in setup.work_types if not w.in_second_period]
    names = [w.short for w in main if w.short]
    apart = [w.short or w.title for w in setup.work_types if w.in_second_period]
    what = ", ".join(names) if names else setup.work_names
    out = {}
    for token, end in (("periods", ""), ("periods_after", "_after")):
        parts = [f"{values.get(f'defect_liability{end}') or ''} for {what}"]
        if second and main:
            whose = ", ".join([second.text, *(apart if second.with_works else [])])
            parts.append(f"{values.get(second.field + end) or ''} for {whose}")
        out[token] = ", ".join(parts)
    return out


def _registration(setup: Setup, contractor_class: str) -> dict[str, str]:
    """Who may bid: the class of the contractor and what the works picked ask for besides."""
    text = setup.format.registration
    more = list(dict.fromkeys(w.eligibility for w in setup.work_types if w.eligibility))
    also = {"also_asked": f"& {' & '.join(more)}" if more else ""}
    if text is None:  # the officer writes it in full
        return also | dict.fromkeys(("registration", "registration_column", "bidders"),
                                    contractor_class)  # fmt: skip
    with_class = setup.is_asked(text.code)

    def listed(first: str) -> str:
        parts = [first.format(class_of_contractor=contractor_class)] if with_class else []
        parts += more
        if len(parts) == 1:
            return parts[0]
        return " ".join(f"{n}) {part}" for n, part in enumerate(parts, start=1))

    bidders = text.bidders.format(class_of_contractor=contractor_class)
    return also | {
        "registration": listed(text.full),
        "registration_column": listed(text.full if more else text.column),
        "bidders": text.several if more else bidders,
    }


def setup_blanks(fields: list[FieldDef]) -> set[str]:
    """Every {blank} a clause may use when these fields are on the form (see `setup_tokens`)."""
    out = {*_OFFICE, "work_title", "name_of_work_upper", "name_of_work_bare"}
    for f in fields:
        if f.type in ("items", "requirements"):
            continue
        out.add(f.name)
        if f.type == "amount":
            out |= {f"{f.name}_{form}" for form in _AMOUNT_FORMS}
        elif f.type == "datetime":
            stem = f.name.removesuffix("_at")
            out |= {f"{stem}_{form}" for form in _MOMENT_FORMS}
        elif f.name == "prebid":
            out |= {f"prebid_rule_{n}" for n in range(1, len(_MEETING_RULES) + 1)}
        elif f.name == "financial_year":
            out |= {f"{f.name}_{form}" for form in _YEAR_FORMS}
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
        if f.type == "requirements":
            if problem := _requirements_problem(raw, template.setup):
                errors[f.name] = problem
            continue
        if f.type == "items" and template.setup:
            titles = {w.key: w.title for w in template.setup.sub_works}
            _, problem = parse_sub_works(raw, list(titles))
            if problem:
                key, colon, rest = problem.partition(":")
                errors[f.name] = f"{titles.get(key, key)}:{rest}" if colon else problem
            continue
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
            elif f.widget == "meeting" and text != NOT_APPLICABLE:
                if held := meeting_start(text):
                    parsed[f.name] = held
                else:
                    errors[f.name] = "Give the date, the time and the place of the conference"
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
    if end and (meeting := parsed.get("prebid")) and meeting >= end:
        errors["prebid"] = "Must be before the bid submission end"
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
        if template.setup:
            works, _ = parse_sub_works(
                values[items_field.name], [w.key for w in template.setup.sub_works]
            )
            expected = rounded(grand_total(works))
        else:
            items, _ = parse_items(values[items_field.name])
            expected = rounded(total(items))
        if cost and cost != expected and "estimated_cost" not in errors:
            errors["estimated_cost"] = (
                f"Must equal the Schedule B total, rounded: Rs. {indian(Decimal(expected))}"
            )

    if template.setup:
        warnings += _rule_warnings(template, values, parsed, errors)
    return errors, warnings


def _rule_warnings(
    template: TenderTemplate, values: dict[str, Any], parsed: dict[str, Any], errors: dict[str, str]
) -> list[dict[str, str]]:
    """The officer's value differs from the division's rule. Special cases exist, so it only
    warns; the estimated cost is the exception, it must be the Schedule B total."""
    assert template.setup is not None
    out: list[dict[str, str]] = []
    for name, ruled in calculate(values, template.setup).items():
        given = values.get(name)
        if name == "estimated_cost" or name in errors or given in (None, ""):
            continue
        same = parsed[name] == Decimal(ruled.value) if name in parsed else given == ruled.value
        if not same:
            shown = indian(Decimal(ruled.value)) if name in parsed else ruled.value
            prefix = "Rs. " if name in parsed else ""
            out.append({"field": name, "message": f"The rule gives {prefix}{shown}: {ruled.rule}."})
    halves = [parsed[n] for n in ("sd_initial", "sd_from_bills") if n in parsed]
    if (
        len(halves) == 2
        and "security_deposit" in parsed
        and sum(halves) != parsed["security_deposit"]
    ):
        out.append(
            {"field": "sd_from_bills",
             "message": "The two parts of the security deposit do not add up to it."}
        )  # fmt: skip
    return out


def asked(values: dict[str, Any]) -> list[dict[str, Any]]:
    """The bidder documents and criteria that are asked for: the form also keeps the usual ones
    the officer unticked ("included": false), so that they can be ticked again. The class of
    contractor is named as the officer chose it."""
    rows = [r for r in values.get("requirements") or [] if r.get("included") is not False]
    if not (wanted := class_wanted(values)):
        return rows
    return [{**r, "title": str(r.get("title") or "").replace(CLASS_ASKED, wanted)} for r in rows]


def _requirements_problem(raw: Any, setup: Setup | None) -> str | None:
    """What is wrong with the rows of bidder documents and criteria, naming the row."""
    if raw in (None, "", []):
        return "Missing"
    if not isinstance(raw, list) or len(raw) > 60:
        return "Not a list of documents and criteria"
    if all(isinstance(r, dict) and r.get("included") is False for r in raw):
        return "Ask for at least one document or criterion"
    limits = {r.code: r.limits for r in setup.requirements()} if setup else {}
    seen: set[str] = set()
    for number, row in enumerate(raw, start=1):
        if not isinstance(row, dict):
            return f"Row {number}: not a row"
        code, title = str(row.get("code") or "").strip(), str(row.get("title") or "").strip()
        where = f"Row {number}" + (f" ({title[:60]})" if title else "")
        if not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", code):
            return f"{where}: give it a code such as C1 or X2"
        if code in seen:
            return f"{where}: the code {code} is used twice"
        seen.add(code)
        if row.get("included") is False:
            continue  # not asked for: its limits don't matter until it is ticked again
        if not title or len(title) > 500:
            return f"{where}: write what is asked for, in at most 500 characters"
        check, params = row.get("check"), row.get("params") or {}
        documents = row.get("documents") or []
        if check is not None and check not in CHECKS:
            return f"{where}: unknown check '{check}'"
        if not isinstance(params, dict) or not isinstance(documents, list):
            return f"{where}: not in the expected form"
        if not all(isinstance(d, str) and 0 < len(d.strip()) <= 200 for d in documents):
            return f"{where}: each document needs a name of at most 200 characters"
        if problems := validate_params(check, params):
            return f"{where}: {problems[0]}"
        if check is None and not documents and not row.get("custom"):
            return f"{where}: say which document proves it"
        for name, (low, high) in limits.get(code, {}).items():
            value = params.get(name)
            if isinstance(value, int | float) and not low <= value <= high:
                return f"{where}: {name.replace('_', ' ')} must be from {low:g} to {high:g}"
    return None
