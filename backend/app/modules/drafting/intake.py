"""Read the officer's own words (typed, or a corrected transcript) into the tender's fields.

The AI only READS. For every field it either returns the value with the exact words it came
from, or nothing. It must not work anything out (no "EMD is 1%"), fill in what is usual, or
guess dates. Then code checks the answer, because a model can still slip:

  * the quoted words must really be in the officer's text, or the value is dropped
  * an amount must match what code itself reads from those words ("35 lakh" = 35,00,000)
  * a value the model is unsure about is not used; the officer is asked instead

The result never overwrites what the officer typed into a field themselves: a disagreement
is reported back to them to decide.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from app.core.config import get_settings
from app.infrastructure.ai.llm import LLMClient, Text
from app.modules.drafting.documents.template import TenderTemplate
from app.modules.drafting.documents.values import parse_amount

SYSTEM = """You help a Public Works Department officer in Maharashtra create a tender.
The officer described the tender in their own words (typed, or spoken and transcribed; it may
mix English, Marathi and Hindi). Fill in the listed fields ONLY from what the officer said.

Strict rules:
- Never guess, assume, compute or fill in what is "usual". If the officer did not clearly say a
  value, return null for it. Do NOT calculate EMD, security deposit, dates or periods from other
  values. Do NOT use default places, fees or eligibility from your own knowledge.
- "quote" must be the officer's exact words that give the value, copied character for character
  from their text. Quote the SHORTEST part that names this one value, e.g. "EMD Rs. 24,600"
  or "Rs. 24,900 to be deducted from running bills". For an amount, the quote must contain
  that amount and no other number. If you cannot quote it, the value must be null.
- Amounts: return plain rupees as digits, e.g. "35 lakh" -> "3500000", "Rs. 13,24,956/-" ->
  "1324956", "1.2 crore" -> "12000000". Keep paise only if the officer said them.
- Dates and times: return "YYYY-MM-DDTHH:MM" (India time). If the date, month, year or time is
  missing or relative ("next Monday", "in two weeks"), return null and explain in "unclear".
- Text fields: copy the officer's wording; do not translate, shorten or improve it. Leave out
  only words that just name the field, e.g. "Name of work:" or "Pre-bid meeting on". If the name
  of work is given only in Marathi or Hindi, return null and say so in "unclear".
- If the officer gave two different values for the same field, return null and list both in
  "unclear".
- confidence: 0 to 1, how sure you are the value is exactly what the officer meant."""


@dataclass
class FieldReading:
    value: str | None
    quote: str | None
    confidence: float


@dataclass
class Intake:
    readings: dict[str, FieldReading] = field(default_factory=dict)
    unclear: list[dict[str, str]] = field(default_factory=list)  # [{field, reason}]
    model: str | None = None


def intake_schema(template: TenderTemplate) -> dict[str, Any]:
    reading = {
        "type": "object",
        "additionalProperties": False,
        "required": ["value", "quote", "confidence"],
        "properties": {
            "value": {"type": ["string", "null"]},
            "quote": {"type": ["string", "null"]},
            "confidence": {"type": "number"},
        },
    }
    names = [f.name for f in _readable(template)]
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["fields", "unclear"],
        "properties": {
            "fields": {
                "type": "object",
                "additionalProperties": False,
                "required": names,
                "properties": {n: reading for n in names},
            },
            "unclear": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["field", "reason"],
                    "properties": {"field": {"type": "string"}, "reason": {"type": "string"}},
                },
            },
        },
    }


def _readable(template: TenderTemplate) -> list[Any]:
    """Fields the AI may read from text: single values only, not a table. With a setup the
    estimated cost is the total of Schedule B, so it is not read either."""
    return [
        f
        for f in template.fields
        if f.type not in ("items", "requirements")
        and not (template.setup and f.name == "estimated_cost")
    ]


def _field_list(template: TenderTemplate) -> str:
    lines = []
    for f in _readable(template):
        hint = {"amount": "rupees, digits only", "datetime": "YYYY-MM-DDTHH:MM"}.get(f.type, "text")
        extra = f"; example: {f.example}" if f.example else ""
        lines.append(f"- {f.name}: {f.label} ({hint}{extra})")
    return "\n".join(lines)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


_SCALE = {"crore": 10**7, "cr": 10**7, "lakh": 10**5, "lac": 10**5, "lakhs": 10**5,
          "lacs": 10**5, "thousand": 1000, "k": 1000}  # fmt: skip


def amount_from_words(quote: str) -> Decimal | None:
    """What code itself reads as the amount in the quoted words, or None if it can't tell.
    "Rs. 35,00,604/-" -> 3500604; "35 lakh" -> 3500000; "1.25 crore" -> 12500000."""
    text = quote.lower().replace("rs.", " ").replace("rs", " ").replace("₹", " ").replace("/-", " ")
    numbers = re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(crore|cr|lakhs?|lacs?|thousand|k)?\b", text)
    if len(numbers) != 1:
        return None
    digits, scale = numbers[0]
    try:
        value = Decimal(digits.replace(",", ""))
    except InvalidOperation:
        return None
    return value * _SCALE[scale] if scale else value


async def read_tender_details(llm: LLMClient, template: TenderTemplate, text: str) -> Intake:
    prompt = (
        f"Tender format: {template.title}\n\nFields:\n{_field_list(template)}\n\n"
        f"Officer's text:\n<<<\n{text}\n>>>"
    )
    result = await llm.complete_json(
        system=SYSTEM,
        content=[Text(prompt)],
        schema_name="tender_intake",
        schema=intake_schema(template),
    )
    low = get_settings().ai_low_confidence
    haystack = _norm(text)
    intake = Intake(model=result.model)
    intake.unclear = [
        {"field": str(u.get("field", "")), "reason": str(u.get("reason", ""))}
        for u in result.data.get("unclear", [])
    ]
    for f in _readable(template):
        raw = (result.data.get("fields") or {}).get(f.name) or {}
        value = raw.get("value")
        quote = raw.get("quote")
        confidence = float(raw.get("confidence") or 0)
        if value in (None, ""):
            continue
        value = str(value).strip()

        def drop(reason: str, name: str = f.name, shown: str = value) -> None:
            intake.unclear.append({"field": name, "reason": f"{reason} (AI read: {shown!r})"})

        if not quote or _norm(str(quote)) not in haystack:
            drop("The AI's source words were not found in your text, so the value was not used")
            continue
        if f.type == "amount":
            try:
                ai_amount = parse_amount(value)
            except InvalidOperation:
                drop("Not a clear amount")
                continue
            mine = amount_from_words(str(quote))
            if mine is None or mine != ai_amount:
                drop(f"The amount in your words ({quote!r}) is not clear enough to use")
                continue
            value = str(ai_amount)
        if confidence < low:
            drop("The AI was not sure about this")
            continue
        intake.readings[f.name] = FieldReading(value=value, quote=str(quote), confidence=confidence)
    return intake
