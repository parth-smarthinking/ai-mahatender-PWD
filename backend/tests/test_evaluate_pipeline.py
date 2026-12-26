"""The end-to-end AI quality test (app/diagnostics/evaluate_pipeline.py), run without a real AI.

A scripted client answers like a perfect model for bidder B1, so the whole harness (merging,
the production pipeline, scoring, the gate) is checked offline and for free."""

import copy
from typing import Any

import yaml

from app.diagnostics.evaluate_pipeline import (
    GoldenPart,
    combine,
    evaluate,
    gate,
    overall,
    report,
    score_split,
    summarise,
    verdict_kind,
)
from app.diagnostics.evaluate_samples import EXPECTED
from app.infrastructure.ai.llm import Content, LLMResult, Text, Transcript
from app.pipelines.find_parts import Found

B1 = "Suryaprakash Electricals Pvt. Ltd."
B1_TYPES = [
    "electrical_contractor_licence",
    "pwd_registration_certificate",
    "supervisor_competency_certificate",
    "gst_registration_certificate",
    "pan_details",
    "turnover_ca_certificate",
    "work_completion_certificate",
    "bid_capacity_statement",
]
NOTES = {
    "electrical_contractor_licence": f"Electrical contractor licence of {B1} valid to 31.03.2028",
    "pwd_registration_certificate": f"PWD registration of {B1} Electrical category Class A",
    "supervisor_competency_certificate": "Supervisor certificate of Ramesh K. Patil",
    "gst_registration_certificate": f"GST registration 27ZZZCS0001A1Z5 legal name {B1}",
    "pan_details": f"PAN ZZZCS0001A in the name of {B1}",
    "turnover_ca_certificate": f"CA certificate of turnover of {B1} for three years",
    "work_completion_certificate": "Completion of electrification of District Court, Dhule",
    "bid_capacity_statement": f"Bid capacity statement of {B1} with works in hand",
}


def fact(value: Any, page: int = 1) -> dict[str, Any]:
    return {"value": value, "page": page, "quote": str(value), "confidence": 0.95}


def fields_for(doc_type: str, turnover: dict[str, int]) -> dict[str, Any]:
    return {
        "electrical_contractor_licence": {
            "licence_number": fact("EL-1234"),
            "holder_name": fact(B1),
            "issue_date": fact("2023-04-01"),
            "valid_upto": fact("2028-03-31"),
        },
        "pwd_registration_certificate": {
            "registration_number": fact("PWD-55"),
            "contractor_name": fact(B1),
            "category": fact("Electrical"),
            "class": fact("A"),
            "valid_upto": fact("2028-03-31"),
        },
        "supervisor_competency_certificate": {
            "certificate_number": fact("SC-9"),
            "supervisor_name": fact("Ramesh K. Patil"),
            "employer_name": fact(B1),
            "valid_upto": fact("2028-03-31"),
        },
        "gst_registration_certificate": {
            "gstin": fact("27ZZZCS0001A1Z5"),
            "legal_name": fact(B1),
            "address": fact("Nashik"),
            "registration_date": fact("2018-07-01"),
        },
        "pan_details": {"pan": fact("ZZZCS0001A"), "name": fact(B1)},
        "turnover_ca_certificate": {
            "firm_name": fact(B1),
            "turnover_by_fy": fact([{"fy": k, "amount_inr": v} for k, v in turnover.items()]),
            "ca_name": fact("A. Joshi"),
            "ca_membership_no": fact("123456"),
            "udin": fact("26123456ABCDEF1234"),
            "certificate_date": fact("2026-09-30"),
        },
        "work_completion_certificate": {
            "contractor_name": fact(B1),
            "name_of_work": fact(
                "Internal and external electrification of District Court building, Dhule"
            ),
            "client": fact("PWD Dhule"),
            "work_order_number": fact("WO-77"),
            "completed_value_inr": fact(7200000),
            "completion_date": fact("2025-03-28"),
            "issued_by_officer": fact("Executive Engineer"),
        },
        "bid_capacity_statement": {
            "max_turnover_inr": fact(13200000),
            "works_in_hand": fact([]),
            "total_commitments_inr": fact(11000000),
        },
    }[doc_type]


class ScriptedLLM:
    """Answers each kind of call as a perfect model would for B1 (or with `turnover` changed)."""

    def __init__(self, turnover: dict[str, int] | None = None) -> None:
        self.turnover = turnover or {"2023-24": 10500000, "2024-25": 11800000, "2025-26": 13200000}
        self.calls: list[str] = []

    async def complete_json(
        self,
        *,
        system: str,
        content: list[Content],
        schema_name: str,
        schema: dict[str, Any],
        model: str | None = None,
    ) -> LLMResult:
        self.calls.append(schema_name)
        if schema_name == "find_document_pages":
            numbers = [
                int(item.text.split()[2])
                for item in content
                if isinstance(item, Text) and item.text.startswith("--- Page ")
            ]
            rows = [
                {
                    "page": n,
                    "doc_type": B1_TYPES[n - 1],
                    "first_page": True,
                    "title": B1_TYPES[n - 1].replace("_", " "),
                    "notes": NOTES[B1_TYPES[n - 1]],
                    "readable": True,
                }
                for n in numbers
            ]
            data: dict[str, Any] = {"pages": rows}
        elif schema_name.startswith("extract_"):
            doc_type = schema_name.removeprefix("extract_")
            data = {"fields": fields_for(doc_type, self.turnover), "issues": []}
        elif schema_name == "judge_similar_work":
            data = {"similar": True, "confidence": 0.95, "reason": "electrification of a building"}
        elif schema_name == "match_requirements":
            keys = schema["properties"]["answers"]["items"]["properties"]["key"]["enum"]
            data = {
                "answers": [
                    {
                        "key": key,
                        "answer": "not_found" if key.startswith("info:") else "met",
                        "reason": "shown on the page",
                        "pages": [] if key.startswith("info:") else ["F1-P1"],
                        "words": "" if key.startswith("info:") else NOTES[B1_TYPES[0]],
                        "company": "" if key.startswith("info:") else B1,
                    }
                    for key in keys
                ]
            }
        else:
            raise AssertionError(f"unexpected call {schema_name}")
        return LLMResult(data=data, model="gpt-5-mini", input_tokens=1000, output_tokens=100)

    async def transcribe(
        self, *, audio: bytes, filename: str, prompt: str | None = None
    ) -> Transcript:
        raise AssertionError("not used")


# --- the whole harness, offline -------------------------------------------------------------


async def test_a_perfect_ai_gets_every_verdict_right_and_passes() -> None:
    llm = ScriptedLLM()
    run = await evaluate(llm, ["B1"], name="test")
    b1 = run["bidders"]["B1"]
    wrong = {c: v for c, v in b1["verdicts"].items() if v["kind"] != "right"}
    assert wrong == {}, wrong
    assert b1["overall"] == {"want": "QUALIFIED", "got": "QUALIFIED"}
    assert b1["split"]["documents_exact"] == b1["split"]["documents"] == 8
    assert all(f["ok"] for f in b1["fields"]), [f for f in b1["fields"] if not f["ok"]]
    totals = run["totals"]
    assert totals["agreement"] == 1.0
    assert set(totals["stages"]) == {"find_parts", "extract", "similar_work", "match"}
    assert totals["usd"] is not None and totals["usd"] > 0
    assert gate(run, None) == []
    # the same run compared with itself changes nothing
    assert gate(run, copy.deepcopy(run)) == []


async def test_a_wrong_reading_is_caught_as_a_false_not_met() -> None:
    low = {"2023-24": 1000000, "2024-25": 1000000, "2025-26": 1000000}  # far below 50%
    run = await evaluate(ScriptedLLM(turnover=low), ["B1"], name="test")
    c3 = run["bidders"]["B1"]["verdicts"]["C3"]
    assert (c3["want"], c3["got"], c3["kind"]) == ("MET", "NOT_MET", "false_not_met")
    assert any("false NOT_MET" in p for p in gate(run, None))
    assert any(
        f["field"] == "turnover_by_fy" and not f["ok"] for f in run["bidders"]["B1"]["fields"]
    )


# --- scoring and the gate -------------------------------------------------------------------


def test_verdict_kinds_and_overall() -> None:
    assert verdict_kind("MET", "MET") == "right"
    assert verdict_kind("NOT_MET", "MET") == "false_met"
    assert verdict_kind("UNCLEAR", "MET") == "false_met"
    assert verdict_kind("MET", "NOT_MET") == "false_not_met"
    assert verdict_kind("MET", "UNCLEAR") == "unclear"
    assert overall(["MET", "UNCLEAR"]) == "CLARIFICATION_NEEDED"
    assert overall(["MET", "UNCLEAR", "NOT_MET"]) == "DISQUALIFIED"
    assert overall(["MET"]) == "QUALIFIED"


def test_split_scoring_finds_wrong_pages_missed_and_extra_documents() -> None:
    golden = [
        GoldenPart("pan_details", 1, 1, "a.pdf", 0),
        GoldenPart("turnover_ca_certificate", 2, 3, "b.pdf", 0),
    ]
    found = Found(
        parts=[
            {"doc_type": "pan_details", "page_from": 1, "page_to": 1},
            {"doc_type": "turnover_ca_certificate", "page_from": 2, "page_to": 2},
            {"doc_type": "technical_other", "page_from": 3, "page_to": 3},
        ]
    )
    score = score_split(golden, found, 3)
    assert (score["pages_right"], score["documents_exact"]) == (2, 1)
    assert score["missed"] == ["b.pdf"]
    assert {"doc_type": "technical_other", "pages": "3-3"} in score["extra"]


def _run(verdicts: dict[str, tuple[str, str]], unclear: int = 0) -> dict[str, Any]:
    rows = {c: {"want": w, "got": g, "kind": verdict_kind(w, g)} for c, (w, g) in verdicts.items()}
    right = sum(r["kind"] == "right" for r in rows.values())
    return {
        "run": {"name": "x", "when": "now", "commit": None},
        "bidders": {"B1": {"verdicts": rows}},
        "totals": {
            "false_met": sum(r["kind"] == "false_met" for r in rows.values()),
            "false_not_met": sum(r["kind"] == "false_not_met" for r in rows.values()),
            "unclear_total": sum(r["got"] == "UNCLEAR" for r in rows.values()) + unclear,
            "agreement": right / len(rows),
        },
    }


def test_gate_against_a_baseline() -> None:
    baseline = _run({"C1": ("MET", "MET"), "C2": ("NOT_MET", "NOT_MET"), "C3": ("MET", "MET")})
    assert gate(baseline, baseline) == []
    worse = _run({"C1": ("MET", "UNCLEAR"), "C2": ("NOT_MET", "MET"), "C3": ("MET", "MET")})
    problems = gate(worse, baseline)
    assert any("C2 flipped NOT_MET -> MET" in p for p in problems)
    assert any("false MET" in p for p in problems)
    assert any("UNCLEAR rose" in p for p in problems)
    assert any("agreement fell" in p for p in problems)


def test_the_golden_file_has_a_verdict_for_every_template_criterion() -> None:
    expected = yaml.safe_load(EXPECTED.read_text(encoding="utf-8"))
    for code, bidder in expected["bidders"].items():
        assert set(bidder["criteria"]) == {f"C{n}" for n in range(1, 9)}, code


# --- repeated runs (--repeat) -----------------------------------------------------------------


def _full_run(gots: dict[str, str], pages_right: int = 4, usd_tokens: int = 1000) -> dict[str, Any]:
    """One run of one bidder whose golden verdicts are all MET."""
    usage = {"calls": 1, "input_tokens": usd_tokens, "cached_input_tokens": 0, "output_tokens": 0,
             "reasoning_tokens": 0}  # fmt: skip
    verdicts = {
        c: {
            "want": "MET",
            "got": g,
            "kind": verdict_kind("MET", g),
            "rule_only": "MET",
            "ai": None,
            "reason": "",
        }
        for c, g in gots.items()
    }
    bidder = {
        "name": "B", "designed_to_test": "", "fields": [{"ok": True}], "unread_pages": [],
        "split": {"pages": 4, "pages_right": pages_right, "documents": 2, "documents_exact": 2,
                  "missed": [], "extra": []},
        "verdicts": verdicts, "seconds": 10.0,
        "overall": {"want": "QUALIFIED", "got": overall(list(gots.values()))},
        "usage": {"match": {**usage, "models": {"gpt-5-mini": dict(usage)}}},
    }  # fmt: skip
    bidders = {"B1": bidder}
    return {"run": {"name": "x", "when": "now", "commit": None}, "bidders": bidders,
            "totals": summarise(bidders)}  # fmt: skip


def test_one_random_slip_decides_nothing() -> None:
    runs = [
        _full_run({"C1": "MET", "C2": "MET"}),
        _full_run({"C1": "UNCLEAR", "C2": "MET"}),  # the AI slipped once
        _full_run({"C1": "MET", "C2": "MET"}),
    ]
    run = combine(runs)
    c1 = run["bidders"]["B1"]["verdicts"]["C1"]
    assert c1["got"] == "MET" and c1["kind"] == "right"
    assert c1["runs"] == ["MET", "UNCLEAR", "MET"]
    assert run["totals"]["unclear_total"] == 0 and run["totals"]["agreement"] == 1
    assert run["run"]["repeats"] == 3
    assert gate(run, _full_run({"C1": "MET", "C2": "MET"})) == []
    assert "[runs: MET, UNCLEAR, MET]" in report(run, None, [])


def test_a_false_verdict_in_any_run_still_fails_and_the_worst_split_counts() -> None:
    runs = [
        _full_run({"C1": "MET"}),
        _full_run({"C1": "NOT_MET"}, pages_right=3),  # a false NOT_MET, once
        _full_run({"C1": "MET"}),
    ]
    run = combine(runs)
    assert run["bidders"]["B1"]["verdicts"]["C1"]["got"] == "MET"  # the majority
    assert run["totals"]["false_not_met"] == 1  # but any run's counts
    assert any("false NOT_MET" in p for p in gate(run, None))
    assert run["totals"]["pages_right"] == 3  # the worst run's split


def test_cost_is_per_run_and_one_run_is_unchanged() -> None:
    runs = [_full_run({"C1": "MET"}, usd_tokens=1000), _full_run({"C1": "MET"}, usd_tokens=3000)]
    run = combine(runs)
    assert run["totals"]["usage"]["input_tokens"] == 2000  # the mean, not the sum
    single = _full_run({"C1": "MET"})
    assert combine([single]) is single
