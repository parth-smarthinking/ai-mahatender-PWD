"""Run the real AI on the synthetic sample bidders and compare with the golden answers.

    make ai-eval              all five bidders
    make ai-eval B="B2 B4"    only some

Uses the configured provider (AI_PROVIDER, AI_MODEL). Synthetic samples only: this reads
samples/synthetic, never real documents. Prints, per document, what the model classified
it as and whether the key values match samples/expected/PWDE-2026-001.expected.yaml.

This is our "exam" for the AI: rerun it after changing a prompt, model or schema, and the
score shows whether it got better or worse.
"""

import argparse
import asyncio
import re
from pathlib import Path
from typing import Any

import yaml

from app.ai.doc_types import load_document_types
from app.ai.extract import Extraction, extract_document
from app.ai.llm import make_client
from app.ai.pages import read_pages
from app.core.config import EXTERNAL_PROVIDERS, REPO_ROOT, get_settings

EXPECTED = REPO_ROOT / "samples/expected/PWDE-2026-001.expected.yaml"
CONCURRENCY = 4  # documents in flight at once


def true_type(path: Path) -> str:
    """'06_turnover_ca_certificate.pdf' -> 'turnover_ca_certificate'"""
    return re.sub(r"^\d+_|_\d+$", "", path.stem)


def checks(
    doc: str, ex: Extraction, criteria: dict[str, Any], index: int
) -> list[tuple[str, Any, Any]]:
    """(what, expected, got) for the values the evaluation in step 7 will rely on."""
    f = {k: v.get("value") for k, v in ex.fields.items()}
    if doc == "electrical_contractor_licence":
        return [("valid_upto", criteria["C1"].get("valid_upto"), f.get("valid_upto"))]
    if doc == "pwd_registration_certificate":
        c2 = criteria["C2"]
        return [
            ("category", c2.get("category"), f.get("category")),
            ("class", c2.get("class"), f.get("class")),
        ]
    if doc == "turnover_ca_certificate":
        want = {str(k): v for k, v in (criteria["C3"].get("turnover_by_fy") or {}).items()}
        return [("turnover_by_fy", want, f.get("turnover_by_fy"))]
    if doc == "work_completion_certificate":
        works = criteria["C4"].get("works") or []
        if index < len(works):
            w = works[index]
            return [
                ("completed_value", w.get("value"), f.get("completed_value_inr")),
                ("completion_date", str(w.get("completed")), f.get("completion_date")),
            ]
        return [("readable?", "expected UNCLEAR", ex.low_confidence_fields or "all confident")]
    if doc == "bid_capacity_statement":
        c5 = criteria["C5"]
        return [
            ("A max turnover", c5.get("A"), f.get("max_turnover_inr")),
            ("B commitments", c5.get("B"), f.get("total_commitments_inr")),
        ]
    return []


def same(expected: Any, got: Any) -> bool:
    if isinstance(expected, (int, float)) and isinstance(got, (int, float)):
        return abs(expected - got) < 1
    if isinstance(expected, dict) and isinstance(got, dict):
        return expected.keys() == got.keys() and all(same(expected[k], got[k]) for k in expected)
    return str(expected).strip().lower() == str(got).strip().lower()


async def evaluate(bidders: list[str]) -> None:
    settings = get_settings()
    expected = yaml.safe_load(EXPECTED.read_text())["bidders"]
    types = load_document_types()
    llm = make_client()
    limit = asyncio.Semaphore(CONCURRENCY)

    async def one(path: Path) -> tuple[Path, Extraction]:
        async with limit:
            # reading the file is blocking too, so it happens in the thread as well
            pages = await asyncio.to_thread(
                lambda: read_pages(path.read_bytes(), "application/pdf", settings.ai_max_pages)
            )
            ex = await extract_document(
                llm,
                pages,
                types,
                label=None,
                low_confidence=settings.ai_low_confidence,
                hard_model=settings.ai_model_second_reading,
            )
            return path, ex

    totals = {"docs": 0, "type_ok": 0, "values": 0, "values_ok": 0, "in": 0, "out": 0}
    for code in bidders:
        info = expected[code]
        files = sorted((REPO_ROOT / info["folder"]).glob("*.pdf"))
        print(f"\n=== {code} {info['name']}  ({info['designed_to_test']})")
        results = await asyncio.gather(*(one(p) for p in files))
        for path, ex in results:
            want_type = true_type(path)
            type_ok = ex.doc_type == want_type
            index = int(path.stem[-1]) - 1 if path.stem[-1].isdigit() else 0
            rows = checks(want_type, ex, info["criteria"], index)
            totals["docs"] += 1
            totals["type_ok"] += type_ok
            totals["in"] += ex.input_tokens
            totals["out"] += ex.output_tokens
            src = "+".join(sorted({p["source"] for p in ex.pages}))
            print(
                f"  {'✓' if type_ok else '✗'} {path.name:<45} {src:<6} "
                f"as {ex.doc_type} ({ex.classification_confidence:.2f})"
            )
            for what, want, got in rows:
                if want == "expected UNCLEAR":
                    print(f"      · {what:<16} low-confidence: {got}")
                    continue
                ok = same(want, got)
                totals["values"] += 1
                totals["values_ok"] += ok
                print(f"      {'✓' if ok else '✗'} {what:<16} expected {want!r:<28} got {got!r}")
            for issue in ex.issues[:3]:
                print(f"      ! {issue[:110]}")

    print(
        f"\nDocument types: {totals['type_ok']}/{totals['docs']}   "
        f"Key values: {totals['values_ok']}/{totals['values']}   "
        f"Tokens: {totals['in']:,} in / {totals['out']:,} out   (model {settings.ai_model})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bidders", nargs="*", default=["B1", "B2", "B3", "B4", "B5"])
    args = parser.parse_args()
    if get_settings().ai_provider not in EXTERNAL_PROVIDERS:
        raise SystemExit("Set AI_PROVIDER=anthropic (or openai) and its key in .env to run this")
    asyncio.run(evaluate(args.bidders))


if __name__ == "__main__":
    main()
