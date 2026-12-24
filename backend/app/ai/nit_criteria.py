"""Read a tender notice (NIT) and propose the tender's criteria.

The question to the model is built from the criteria template: for each template criterion,
"is it in this NIT, and what are its figures?", asking for exactly the parameters that
criterion's check accepts (e.g. percent_of_estimated_cost for C3). Plus: tender facts to
cross-check against the tender record, and any criteria the template doesn't have.

`plan_criteria` then merges the answers with the template:
- a figure the AI read clearly and that passes validation comes from the NIT,
- anything else keeps the template value and the criterion is marked needs_verification.
The officer reviews the result; nothing here decides alone.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from app.ai.extract import SYSTEM_RULES, _content
from app.ai.llm import LLMClient, Text
from app.ai.pages import Page
from app.criteria.checks import CHECKS, normalize_class, validate_params
from app.criteria.rules import rupees
from app.criteria.template import CriteriaTemplate, TemplateCriterion


def _nullable(kind: str) -> dict[str, Any]:
    return {"type": [kind, "null"]}


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _fact(kind: str) -> dict[str, Any]:
    return _object(
        {
            "value": _nullable(kind),
            "page": _nullable("integer"),
            "quote": _nullable("string"),
            "confidence": {"type": "number"},
        }
    )


TENDER_FACTS = {
    "name_of_work": "string",
    "estimated_cost_inr": "number",
    "emd_inr": "number",
    "completion_months": "number",
    "bid_submission_end_date": "string",
}


def _param_schema(criterion: TemplateCriterion) -> dict[str, Any]:
    kinds = CHECKS[criterion.check].params
    return _object(
        {
            name: _nullable("number" if kind in ("percent", "positive", "years") else "string")
            for name, kind in kinds.items()
        }
    )


def nit_schema(template: CriteriaTemplate) -> dict[str, Any]:
    criteria = {
        c.code: _object(
            {
                "present": {"type": "boolean"},
                "page": _nullable("integer"),
                "quote": _nullable("string"),
                "confidence": {"type": "number"},
                "params": _param_schema(c),
            }
        )
        for c in template.criteria
    }
    extra = _object(
        {"title": {"type": "string"}, "text": {"type": "string"}, "page": _nullable("integer")}
    )
    return _object(
        {
            "tender": _object({k: _fact(v) for k, v in TENDER_FACTS.items()}),
            "criteria": _object(criteria),
            "additional_criteria": {"type": "array", "items": extra},
            "issues": {"type": "array", "items": {"type": "string"}},
        }
    )


# What each figure means, so the model knows what to look for in the NIT's wording.
PARAM_HINTS = {
    "required_class": "PWD registration class as one letter, e.g. A",
    "percent_of_estimated_cost": "minimum average turnover as % of the estimated cost",
    "turnover_years": "number of financial years averaged",
    "one_work_percent": "one similar work of at least this % of the estimated cost",
    "two_works_percent": "two similar works each of at least this %",
    "three_works_percent": "three similar works each of at least this %",
    "similar_work_lookback_years": "works completed in the last N years",
    "similar_work_definition": "the NIT's own wording of what counts as 'similar work'",
    "M": "the multiplier in the bid capacity formula, e.g. 2.5 in '2.5 x A x N - B'",
}


def _question(template: CriteriaTemplate) -> str:
    lines = [
        "This is a tender notice (NIT). Report its tender facts, and for each criterion below "
        "whether the NIT contains it and with which figures (percentages as numbers: 50% -> 50).",
        "",
    ]
    for c in template.criteria:
        figures = "; ".join(f"{p} = {PARAM_HINTS.get(p, p)}" for p in CHECKS[c.check].params)
        lines.append(f"- {c.code}: {c.title}" + (f" (figures: {figures})" if figures else ""))
    lines += [
        "",
        "additional_criteria: ONLY bidder eligibility or qualification requirements that none "
        "of the criteria above covers. Do NOT include: documents that prove a listed criterion "
        "(CA certificate, completion certificates, capacity statement), fees, EMD, performance "
        "security, financial-bid conditions, or procedures. Usually this list is empty.",
    ]
    return "\n".join(lines)


async def read_nit(
    llm: LLMClient, pages: list[Page], template: CriteriaTemplate
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns (answer, usage)."""
    result = await llm.complete_json(
        system=SYSTEM_RULES,
        content=[Text(_question(template)), *_content(pages)],
        schema_name="read_nit_criteria",
        schema=nit_schema(template),
    )
    usage = {
        "model": result.model,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
    }
    return result.data, usage


@dataclass
class PlannedCriterion:
    code: str
    title: str
    check: str | None
    template: TemplateCriterion | None
    params: dict[str, Any]
    needs_verification: bool
    evidence: dict[str, Any]
    rule_text: str | None = None


@dataclass
class Plan:
    criteria: list[PlannedCriterion] = field(default_factory=list)
    not_in_nit: list[str] = field(default_factory=list)
    mismatches: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


def plan_criteria(
    answer: dict[str, Any],
    template: CriteriaTemplate,
    low_confidence: float,
    tender_values: dict[str, Any],
) -> Plan:
    plan = Plan(issues=list(answer.get("issues") or []))

    for item in template.criteria:
        found = answer["criteria"].get(item.code) or {}
        confidence = float(found.get("confidence", 0))
        if not found.get("present") and confidence >= low_confidence:
            plan.not_in_nit.append(f"{item.code} {item.title}")
            continue  # the NIT clearly doesn't ask for it

        params = template.params_for(item)
        from_nit, from_template = [], []
        for name, value in (found.get("params") or {}).items():
            if value is None or confidence < low_confidence:
                continue
            if CHECKS[item.check].params.get(name) == "class":
                value = normalize_class(value) or value  # "Class A" -> "A"
            candidate = {**params, name: value}
            if validate_params(item.check, candidate):
                plan.issues.append(f"{item.code}: NIT value {name}={value!r} is not usable")
                continue
            params = candidate
            from_nit.append(name)
        from_template = [k for k in params if k not in from_nit]
        sure = found.get("present") and confidence >= low_confidence
        plan.criteria.append(
            PlannedCriterion(
                code=item.code,
                title=item.title,
                check=item.check,
                template=item,
                params=params,
                # template "verify" flags stay; anything not clearly read is flagged too
                needs_verification=item.verify
                or not sure
                or bool(from_template and not from_nit and CHECKS[item.check].params),
                evidence={
                    "page": found.get("page"),
                    "quote": found.get("quote"),
                    "confidence": confidence,
                    "from_nit": from_nit,
                    "from_template": from_template,
                },
            )
        )

    next_number = len(template.criteria) + 1
    for extra in answer.get("additional_criteria") or []:
        plan.criteria.append(
            PlannedCriterion(
                code=f"C{next_number}",
                title=extra["title"][:500],
                check=None,  # a custom criterion: the officer judges it
                template=None,
                params={},
                needs_verification=True,
                evidence={
                    "page": extra.get("page"),
                    "quote": extra.get("text"),
                    "confidence": None,
                    "from_nit": [],
                    "from_template": [],
                },
                rule_text=extra.get("text"),
            )
        )
        next_number += 1

    plan.mismatches = _compare_tender(answer.get("tender") or {}, tender_values, low_confidence)
    return plan


def _compare_tender(
    nit: dict[str, Any], record: dict[str, Any], low_confidence: float
) -> list[str]:
    """Where the NIT and the tender record disagree. Reported, never changed: the record was
    entered by a person."""
    problems = []
    labels = {
        "estimated_cost_inr": "estimated cost",
        "emd_inr": "EMD",
        "completion_months": "completion period (months)",
    }
    for key, label in labels.items():
        fact = nit.get(key) or {}
        mine = record.get(key)
        if fact.get("value") is None or mine is None or fact.get("confidence", 0) < low_confidence:
            continue
        theirs = Decimal(str(fact["value"]))
        if theirs != Decimal(str(mine)):
            show = rupees if key != "completion_months" else str
            problems.append(
                f"NIT {label} is {show(theirs)} (page {fact.get('page')}) but the "
                f"tender record has {show(Decimal(str(mine)))}"
            )
    end = nit.get("bid_submission_end_date") or {}
    nit_end, record_end = end.get("value"), record.get("bid_end")
    readable = end.get("confidence", 0) >= low_confidence
    if nit_end and record_end and readable and not str(nit_end).startswith(record_end):
        problems.append(f"NIT bid end date is {nit_end} but the tender record has {record_end}")
    return problems
