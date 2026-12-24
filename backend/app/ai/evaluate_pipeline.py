"""End-to-end AI quality test: the whole bidder pipeline against the golden answers.

    make ai-eval-pipeline                      all five synthetic bidders
    make ai-eval-pipeline B="B2 B4"            only some
    make ai-eval-pipeline SAVE=baseline        keep the run (samples/eval-runs/baseline.json)
    make ai-eval-pipeline COMPARE=baseline     compare with a kept run and apply the gate

`make ai-eval` checks only field extraction on single files. This one checks what officers
see. Each bidder's files are merged into ONE PDF, as officers receive them, and go through
the same code as production:

    find_parts (split the PDF, notes per page) -> document.extract per part
    -> similar-work judgement -> bid.check matching -> verify() per criterion

Then it scores:
  - page splits    each page's type, and each document's exact page range
  - field values   the facts the rules use (the checks of evaluate_samples.py)
  - verdicts       MET / NOT_MET / UNCLEAR per criterion, and the bidder's overall result
  - cost           tokens per stage, with an estimated price

The quality gate (every AI change must pass it):
  - no false MET (a criterion passed that should not) and no false NOT_MET
  - with COMPARE: no verdict flipped between MET and NOT_MET, no new false result,
    not more UNCLEAR, and verdict agreement not lower than the kept run.
The process exits with 1 when the gate fails, so it can run in CI.

Criteria are the department template (domain/criteria_template_pwd_electrical.yaml) with
the synthetic tender's values; reading criteria from the NIT is not part of this test.
Synthetic samples only: it reads samples/synthetic, never real documents.
"""

import argparse
import asyncio
import hashlib
import io
import json
import subprocess
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import yaml

from app.ai.doc_types import DocType, load_document_types
from app.ai.evaluate_samples import EXPECTED, checks, same, true_type
from app.ai.extract import Extraction, extract_document
from app.ai.find_parts import NOTHING, Found, find_parts, page_notes, type_list
from app.ai.llm import LLMClient, make_client
from app.ai.match import NotedPage, Requirement, match_requirements
from app.ai.pages import pages_to_read, read_pages, stream_pages
from app.ai.similar_work import judge
from app.ai.usage import PRICES, PRICES_VERSION, UsageMeter, add_usage, estimate
from app.core.config import EXTERNAL_PROVIDERS, REPO_ROOT, get_settings
from app.core.pdfium import PDFIUM_LOCK
from app.criteria.checks import TenderFacts
from app.criteria.rules import BidFacts
from app.criteria.template import load_template
from app.criteria.verification import verify
from app.models import Criterion, Document, DocumentStatus, ResultStatus
from app.schemas.verification import TECHNICAL_TYPES
from app.services.bid_check import INFORMATION, requirements_for
from app.services.evaluation import _checked_facts

RUNS = REPO_ROOT / "samples/eval-runs"
PDF = "application/pdf"
INFO_PREFIX = "info:"  # as app/jobs/check_bid.py
EXTRACT_CONCURRENCY = 4  # parts read at once (production runs them as separate jobs)


# --- the bidder's merged PDF ----------------------------------------------------------------


@dataclass(frozen=True)
class GoldenPart:
    doc_type: str
    page_from: int
    page_to: int
    filename: str
    index: int  # 0 for the first work certificate, 1 for the second...


def merge(files: list[Path]) -> tuple[bytes, list[GoldenPart]]:
    """The bidder's files as one PDF, in name order, and where each one landed."""
    parts: list[GoldenPart] = []
    with PDFIUM_LOCK:
        merged = pdfium.PdfDocument.new()
        sources = []
        try:
            for path in files:
                source = pdfium.PdfDocument(path.read_bytes())
                sources.append(source)
                first = len(merged) + 1
                merged.import_pages(source)
                stem = path.stem
                index = int(stem[-1]) - 1 if stem[-1].isdigit() else 0
                parts.append(GoldenPart(true_type(path), first, len(merged), path.name, index))
            buffer = io.BytesIO()
            merged.save(buffer)
            return buffer.getvalue(), parts
        finally:
            for source in sources:
                source.close()
            merged.close()


# --- the pipeline, as production runs it ----------------------------------------------------


@dataclass
class ReadPart:
    doc_type: str
    page_from: int
    page_to: int
    extraction: Extraction | None  # None: a type with no fields to read (e.g. a declaration)


@dataclass
class PipelineResult:
    pages: int
    found: Found
    parts: list[ReadPart]
    facts: BidFacts
    verdicts: dict[str, dict[str, Any]]  # code -> {status, rule_only, reason, ai}
    unread: list[int]
    seconds: float


def template_criteria(estimated_cost: Decimal) -> list[Criterion]:
    """The department template as a confirmed checklist would hold it (not saved anywhere)."""
    template = load_template("pwd_electrical")
    if template is None:
        raise SystemExit("domain/criteria_template_pwd_electrical.yaml is missing")
    return [
        Criterion(
            id=uuid.uuid4(),
            code=c.code,
            check=c.check,
            title=c.title,
            method=c.method,
            params=template.params_for(c),
            rule_text=c.rule_text,
            evidence_doc_types=list(c.evidence),
            nit_evidence=None,
        )
        for c in template.criteria
    ]


async def read_part(
    llm: LLMClient,
    data: bytes,
    doc_type: DocType,
    page_from: int,
    page_to: int,
    types: dict[str, DocType],
    notes: list[dict[str, Any]],
) -> Extraction:
    """As app/jobs/extract_document.py does for a part whose type find_parts gave."""
    settings = get_settings()
    limit, words = settings.ai_max_pages, doc_type.wanted_words()
    chosen = await asyncio.to_thread(pages_to_read, data, page_from, page_to, limit, words, notes)
    pages = await asyncio.to_thread(
        read_pages, data, PDF, limit, first=page_from, last=page_to, only=chosen
    )
    before = page_from - 1
    pages = [replace(page, number=page.number - before) for page in pages]
    sent = {page.number for page in pages}
    extraction = await extract_document(
        llm,
        pages,
        types,
        label=doc_type.id,
        low_confidence=settings.ai_low_confidence,
        hard_model=settings.ai_model_second_reading if settings.ai_read_twice else None,
        force_label=True,
    )
    for fact in extraction.fields.values():
        page = pages[0].number if len(pages) == 1 else fact.get("page")
        known = isinstance(page, int) and page in sent
        fact["page"] = int(page or 0) + before if known else None
    return extraction


async def run_pipeline(
    llm: LLMClient,
    data: bytes,
    company: str,
    tender: dict[str, Any],
    criteria: list[Criterion],
) -> PipelineResult:
    started = time.perf_counter()
    settings = get_settings()
    types = load_document_types()
    sha256 = hashlib.sha256(data).hexdigest()

    # 1. find_parts: what is on every page (app/jobs/find_parts.py)
    names = {t.id: t.name for t in types.values()}
    pages = stream_pages(
        data, PDF, settings.ai_bidder_max_pages, show_garbled=True, show_pictures=True
    )
    found = await find_parts(llm, pages, type_list(names, set(TECHNICAL_TYPES)))
    notes = page_notes(found, sha256, found.read)

    # 2. read each part of a known type for its fields (one part: the whole file)
    spans = found.parts
    if len(spans) == 1:
        spans = [{**spans[0], "page_from": 1, "page_to": found.read}]
    limit = asyncio.Semaphore(EXTRACT_CONCURRENCY)

    async def one(span: dict[str, Any]) -> ReadPart:
        doc_type = types.get(span["doc_type"])
        extraction = None
        if doc_type is not None:
            async with limit:
                extraction = await read_part(
                    llm, data, doc_type, span["page_from"], span["page_to"], types, found.notes
                )
        return ReadPart(span["doc_type"], span["page_from"], span["page_to"], extraction)

    parts = list(await asyncio.gather(*(one(s) for s in spans)))

    # 3. each part as the document row production would hold (never saved)
    documents = [
        Document(
            id=uuid.uuid4(),
            doc_type=p.doc_type,
            original_filename=f"merged (p {p.page_from}-{p.page_to}).pdf",
            status=DocumentStatus.PROCESSED,
            extracted=p.extraction.as_json() if p.extraction else {},
            reviewed_facts=None,
        )
        for p in parts
    ]

    # 4. similar work, as app/ai/similar_work.py judge_similar_works
    definitions = {
        str(c.params["similar_work_definition"])
        for c in criteria
        if c.check in ("similar_works", "verified_experience")
        and c.params.get("similar_work_definition")
    }
    if len(definitions) == 1:
        definition = definitions.pop()

        async def judged(document: Document) -> None:
            fields = (document.extracted or {}).get("fields") or {}
            name = (fields.get("name_of_work") or {}).get("value")
            if document.doc_type != "work_completion_certificate" or not name:
                return
            client = (fields.get("client") or {}).get("value")
            try:
                answer = await judge(llm, definition, str(name), str(client) if client else None)
            except Exception:  # as production: the evaluation goes on without it
                return
            document.extracted = {**document.extracted, "similar_work": answer}

        await asyncio.gather(*(judged(d) for d in documents))

    # the facts the rules read: production's own code (checklist path, reviewed=True)
    facts = BidFacts(
        company_name=company,
        company_pan=None,
        documents=[_checked_facts(d) for d in documents],
    )

    # 5. bid.check: the AI compares the page notes with every requirement
    noted = [
        NotedPage(f"F1-P{p['page']}", "merged", "merged.pdf", p["page"], p["notes"], p["readable"])
        for p in notes["pages"]
    ]
    estimated = Decimal(str(tender["estimated_cost"]))
    bid_end = str(tender["bid_end_date"])
    tender_facts = TenderFacts(
        estimated, date.fromisoformat(bid_end), tender.get("completion_months")
    )
    # the same requirement text as production (app/services/bid_check.py requirements_for)
    low = settings.ai_low_confidence
    requirements = requirements_for(criteria, tender_facts, facts, low)
    requirements += [Requirement(f"{INFO_PREFIX}{k}", v) for k, v in INFORMATION.items()]
    about = (
        f"Bidder as entered by the officer: {company} (may be a short form; the PAN and "
        f"GST pages give the full name)\n"
        f"Tender: {tender['id']}, {tender['name_of_work']}\n"
        f"Estimated cost: Rs. {estimated}; closing date: {bid_end}"
    )
    matching = await match_requirements(llm, about, requirements, noted)

    # 6. the verdicts (app/criteria/verification.py verify, as evaluate_bid calls it)
    hard = [p["page"] for p in notes["pages"] if not p["readable"]]
    unread = sorted({*notes["unread"], *hard})
    verdicts: dict[str, dict[str, Any]] = {}
    for c in criteria:
        answer = matching.answers.get(str(c.id))
        outcome = verify(c, tender_facts, facts, True, low, answer, not unread)
        rule_only = verify(c, tender_facts, facts, True, low, None, not unread)
        verdicts[c.code] = {
            "status": outcome.status.value,
            "rule_only": rule_only.status.value,
            "reason": outcome.reason,
            "ai": (answer or {}).get("answer"),
        }
    return PipelineResult(
        found.read, found, parts, facts, verdicts, unread, time.perf_counter() - started
    )


# --- scoring --------------------------------------------------------------------------------


def score_split(golden: list[GoldenPart], found: Found, total: int) -> dict[str, Any]:
    want = {p: g.doc_type for g in golden for p in range(g.page_from, g.page_to + 1)}
    got = {p: f["doc_type"] for f in found.parts for p in range(f["page_from"], f["page_to"] + 1)}
    wrong_pages = [
        {"page": p, "want": want.get(p, NOTHING), "got": got.get(p, NOTHING)}
        for p in range(1, total + 1)
        if want.get(p, NOTHING) != got.get(p, NOTHING)
    ]
    spans = {(f["doc_type"], f["page_from"], f["page_to"]) for f in found.parts}
    exact = [g for g in golden if (g.doc_type, g.page_from, g.page_to) in spans]
    golden_spans = {(g.doc_type, g.page_from, g.page_to) for g in golden}
    return {
        "pages": total,
        "pages_right": total - len(wrong_pages),
        "documents": len(golden),
        "documents_exact": len(exact),
        "wrong_pages": wrong_pages,
        "missed": [g.filename for g in golden if g not in exact],
        "extra": [
            {"doc_type": s[0], "pages": f"{s[1]}-{s[2]}"} for s in sorted(spans - golden_spans)
        ],
    }


def score_fields(
    golden: list[GoldenPart], parts: list[ReadPart], criteria: dict[str, Any]
) -> list[dict[str, Any]]:
    """The key values of each golden document, read from the part that covers its first page."""
    rows: list[dict[str, Any]] = []
    for g in golden:
        part = next(
            (
                p
                for p in parts
                if p.doc_type == g.doc_type and p.page_from <= g.page_from <= p.page_to
            ),
            None,
        )
        if part is None or part.extraction is None:
            for what, want, _ in checks(g.doc_type, _empty(g.doc_type), criteria, g.index):
                if want != "expected UNCLEAR":
                    rows.append(_field(g, what, want, None, "document not found"))
            continue
        for what, want, got in checks(g.doc_type, part.extraction, criteria, g.index):
            if want == "expected UNCLEAR":
                continue  # an unreadable scan: the verdict (UNCLEAR) is what is scored
            rows.append(_field(g, what, want, got))
    return rows


def _empty(doc_type: str) -> Extraction:
    return Extraction(doc_type, doc_type, 0.0, "")


def _field(
    g: GoldenPart, what: str, want: Any, got: Any, note: str | None = None
) -> dict[str, Any]:
    row = {"document": g.filename, "field": what, "want": want, "got": got, "ok": same(want, got)}
    if note:
        row["note"] = note
    return row


def overall(statuses: list[str]) -> str:
    if ResultStatus.NOT_MET.value in statuses:
        return "DISQUALIFIED"
    if ResultStatus.UNCLEAR.value in statuses:
        return "CLARIFICATION_NEEDED"
    return "QUALIFIED"


def verdict_kind(want: str, got: str) -> str:
    """right | false_met | false_not_met | unclear (an UNCLEAR where a clear answer was due)."""
    if want == got:
        return "right"
    if got == "MET":
        return "false_met"
    if got == "NOT_MET":
        return "false_not_met"
    return "unclear"


def summarise(bidders: dict[str, Any]) -> dict[str, Any]:
    totals: dict[str, Any] = {
        "verdicts": 0,
        "right": 0,
        "false_met": 0,
        "false_not_met": 0,
        "unclear": 0,
        "unclear_total": 0,
        "overall_right": 0,
        "bidders": len(bidders),
        "pages": 0,
        "pages_right": 0,
        "documents": 0,
        "documents_exact": 0,
        "fields": 0,
        "fields_right": 0,
        "stages": {},
    }
    for b in bidders.values():
        for v in b["verdicts"].values():
            totals["verdicts"] += 1
            totals[v["kind"]] += 1
            totals["unclear_total"] += v["got"] == "UNCLEAR"
        totals["overall_right"] += b["overall"]["want"] == b["overall"]["got"]
        for key in ("pages", "pages_right", "documents", "documents_exact"):
            totals[key] += b["split"][key]
        totals["fields"] += len(b["fields"])
        totals["fields_right"] += sum(f["ok"] for f in b["fields"])
        for name, u in b["usage"].items():
            stage = totals["stages"].setdefault(name, {})
            add_usage(stage, u)
    everything: dict[str, Any] = {}
    for stage in totals["stages"].values():
        stage["usd"] = estimate(stage)
        add_usage(everything, stage)
    totals["usage"] = everything
    totals["usd"] = estimate(everything)
    totals["agreement"] = (
        round(totals["right"] / totals["verdicts"], 4) if totals["verdicts"] else 0
    )
    return totals


def gate(run: dict[str, Any], baseline: dict[str, Any] | None) -> list[str]:
    """What fails the quality gate; [] = passed."""
    t = run["totals"]
    problems = []
    if t["false_met"]:
        problems.append(f"{t['false_met']} false MET (a criterion passed that should not)")
    if t["false_not_met"]:
        problems.append(f"{t['false_not_met']} false NOT_MET (a criterion failed that should not)")
    if baseline is None:
        return problems
    b = baseline["totals"]
    for code, bidder in run["bidders"].items():
        old = baseline["bidders"].get(code)
        if old is None:
            continue
        for criterion, v in bidder["verdicts"].items():
            before = (old["verdicts"].get(criterion) or {}).get("got")
            if {before, v["got"]} == {"MET", "NOT_MET"}:
                problems.append(f"{code} {criterion} flipped {before} -> {v['got']}")
    if t["false_met"] > b["false_met"]:
        problems.append(f"false MET rose {b['false_met']} -> {t['false_met']}")
    if t["false_not_met"] > b["false_not_met"]:
        problems.append(f"false NOT_MET rose {b['false_not_met']} -> {t['false_not_met']}")
    if t["unclear_total"] > b["unclear_total"]:
        problems.append(f"UNCLEAR rose {b['unclear_total']} -> {t['unclear_total']}")
    if t["agreement"] < b["agreement"]:
        problems.append(f"verdict agreement fell {b['agreement']:.0%} -> {t['agreement']:.0%}")
    return problems


def changes(run: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    rows = []
    for code, bidder in run["bidders"].items():
        old = baseline["bidders"].get(code)
        if old is None:
            continue
        for criterion, v in bidder["verdicts"].items():
            before = (old["verdicts"].get(criterion) or {}).get("got")
            if before != v["got"]:
                rows.append(f"{code} {criterion}: {before} -> {v['got']} (golden {v['want']})")
    return rows


# --- one bidder, the whole run, the report --------------------------------------------------


async def evaluate_bidder(
    llm: LLMClient, code: str, info: dict[str, Any], tender: dict[str, Any]
) -> dict[str, Any]:
    files = sorted((REPO_ROOT / info["folder"]).glob("*.pdf"))
    data, golden = await asyncio.to_thread(merge, files)
    criteria = template_criteria(Decimal(str(tender["estimated_cost"])))
    meter = UsageMeter(llm)
    result = await run_pipeline(meter, data, info["name"], tender, criteria)

    verdicts = {}
    for criterion in criteria:
        want = info["criteria"][criterion.code]["status"]
        got = result.verdicts[criterion.code]
        verdicts[criterion.code] = {
            "want": want,
            "got": got["status"],
            "kind": verdict_kind(want, got["status"]),
            "rule_only": got["rule_only"],
            "ai": got["ai"],
            "reason": got["reason"][:300],
        }
    return {
        "name": info["name"],
        "designed_to_test": info["designed_to_test"],
        "split": score_split(golden, result.found, result.pages),
        "fields": score_fields(golden, result.parts, info["criteria"]),
        "verdicts": verdicts,
        "overall": {
            "want": info["overall"],
            "got": overall([v["got"] for v in verdicts.values()]),
        },
        "unread_pages": result.unread,
        "seconds": round(result.seconds, 1),
        "usage": meter.summary()["steps"],
    }


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            check=True,
        )
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], capture_output=True, text=True, cwd=REPO_ROOT
        ).stdout.strip()
        return out.stdout.strip() + ("+changes" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


async def evaluate(
    llm: LLMClient, bidders: list[str], parallel: int = 2, name: str | None = None
) -> dict[str, Any]:
    settings = get_settings()
    expected = yaml.safe_load(EXPECTED.read_text(encoding="utf-8"))
    tender = expected["tender"]
    unknown = [b for b in bidders if b not in expected["bidders"]]
    if unknown:
        raise SystemExit(f"Unknown bidders {unknown}; known: {sorted(expected['bidders'])}")
    limit = asyncio.Semaphore(parallel)

    async def one(code: str) -> tuple[str, dict[str, Any]]:
        async with limit:
            return code, await evaluate_bidder(llm, code, expected["bidders"][code], tender)

    results = dict(await asyncio.gather(*(one(code) for code in bidders)))
    run: dict[str, Any] = {
        "run": {
            "name": name,
            "when": datetime.now(UTC).isoformat(timespec="seconds"),
            "commit": _git_commit(),
            "model": settings.ai_model,
            "hard_model": settings.ai_model_second_reading if settings.ai_read_twice else None,
            "reasoning_effort": settings.ai_reasoning_effort,
            "max_pages": settings.ai_max_pages,
            "low_confidence": settings.ai_low_confidence,
            "bidders": bidders,
            "prices": PRICES_VERSION,
            "prices_usd_per_million": PRICES,
        },
        "bidders": {code: results[code] for code in bidders},
    }
    run["totals"] = summarise(run["bidders"])
    return run


def _usage_row(name: str, u: dict[str, Any]) -> str:
    usd = "?" if u.get("usd") is None else f"${u['usd']:.4f}"
    cached = f"{u['cached_input_tokens'] / u['input_tokens']:.0%}" if u["input_tokens"] else "-"
    seconds = f"{u['seconds']:.0f}" if "seconds" in u else "-"
    return (
        f"    {name:<13} {u['calls']:>5}  {u['input_tokens']:>9,}  {cached:>6}  "
        f"{u['output_tokens']:>8,}  {u.get('reasoning_tokens', 0):>9,}  {seconds:>6}  {usd}"
    )


def _pct(right: int, total: int) -> str:
    return f"{right}/{total} ({right / total:.0%})" if total else "-"


def _each_run(run: dict[str, Any]) -> list[str]:
    each = run["totals"].get("each_run") or []
    if not each:
        return []
    lines = [f"  ({len(each)} runs: verdicts by majority; false MET/NOT_MET, pages, documents"
             " and fields from the worst run; cost per run)"]  # fmt: skip
    for n, t in enumerate(each, 1):
        usd = "?" if t["usd"] is None else f"${t['usd']:.4f}"
        lines.append(
            f"    run {n}: verdicts right {t['right']}/{t['verdicts']}, "
            f"UNCLEAR {t['unclear_total']}, false MET {t['false_met']}, "
            f"false NOT_MET {t['false_not_met']}, {usd}"
        )
    return lines


def report(run: dict[str, Any], baseline: dict[str, Any] | None, problems: list[str]) -> str:
    lines: list[str] = []
    mark = {"right": "ok ", "false_met": "XX ", "false_not_met": "XX ", "unclear": "?? "}
    for code, b in run["bidders"].items():
        s = b["split"]
        lines += [
            "",
            f"=== {code} {b['name']}  ({b['designed_to_test']})",
            f"  split: pages {_pct(s['pages_right'], s['pages'])}, "
            f"documents exact {_pct(s['documents_exact'], s['documents'])}"
            + (f", missed {s['missed']}" if s["missed"] else "")
            + (f", extra {s['extra']}" if s["extra"] else ""),
        ]
        for f in b["fields"]:
            if not f["ok"]:
                lines.append(
                    f"  field  XX {f['document']} {f['field']}: want {f['want']!r} "
                    f"got {f['got']!r}" + (f" ({f['note']})" if f.get("note") else "")
                )
        for criterion, v in b["verdicts"].items():
            extra = "" if v["rule_only"] == v["got"] else f"  [rules alone: {v['rule_only']}]"
            if len(set(v.get("runs", []))) > 1:
                extra += f"  [runs: {', '.join(v['runs'])}]"
            lines.append(
                f"  {mark[v['kind']]}{criterion}  want {v['want']:<8} got {v['got']:<8}"
                f"{extra}" + ("" if v["kind"] == "right" else f"  {v['reason'][:110]}")
            )
        o = b["overall"]
        lines.append(
            f"  overall: want {o['want']}, got {o['got']}"
            f"{'' if o['want'] == o['got'] else '  <-- WRONG'}   ({b['seconds']} s)"
        )

    t = run["totals"]
    lines += [
        "",
        "=== Totals",
        f"  verdicts right     {_pct(t['right'], t['verdicts'])}",
        f"  false MET          {t['false_met']}   (must be 0)",
        f"  false NOT_MET      {t['false_not_met']}   (must be 0)",
        f"  needless UNCLEAR   {t['unclear']}   (UNCLEAR in total: {t['unclear_total']})",
        f"  overall right      {_pct(t['overall_right'], t['bidders'])}",
        f"  pages labelled     {_pct(t['pages_right'], t['pages'])}",
        f"  documents exact    {_pct(t['documents_exact'], t['documents'])}",
        f"  key fields right   {_pct(t['fields_right'], t['fields'])}",
        *_each_run(run),
        "",
        f"  cost by stage (estimate, prices {PRICES_VERSION}; AI s = the calls' seconds added"
        " up, calls run side by side):",
        f"    {'':<13} {'calls':>5}  {'input':>9}  {'cached':>6}  {'output':>8}  "
        f"{'reasoning':>9}  {'AI s':>6}  est. USD",
    ]
    for stage, u in sorted(t["stages"].items()):
        lines.append(_usage_row(stage, u))
    per_bidder = "?" if t["usd"] is None else f"${t['usd'] / max(t['bidders'], 1):.4f}"
    total_usd = "?" if t["usd"] is None else f"${t['usd']:.4f}"
    lines.append(f"    {'total':<13} {total_usd} for {t['bidders']} bidders ({per_bidder} each)")

    if baseline is not None:
        moved = changes(run, baseline)
        b = baseline["totals"]
        lines += [
            "",
            f"=== Compared with '{baseline['run'].get('name')}' "
            f"({baseline['run'].get('when')}, commit {baseline['run'].get('commit')})",
            f"  agreement {b['agreement']:.0%} -> {t['agreement']:.0%}; "
            f"UNCLEAR {b['unclear_total']} -> {t['unclear_total']}; "
            f"cost ${b['usd'] or 0:.4f} -> ${t['usd'] or 0:.4f}",
            *(f"  changed: {row}" for row in moved),
        ]
        if not moved:
            lines.append("  no verdict changed")
    lines += ["", "=== Quality gate: " + ("PASSED" if not problems else "FAILED")]
    lines += [f"  - {p}" for p in problems]
    return "\n".join(lines)


def _mean_usage(each: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-step usage averaged over repeated runs: one run's cost, comparable with old runs."""
    steps: dict[str, dict[str, Any]] = {}
    for usage in each:
        for step, u in usage.items():
            add_usage(steps.setdefault(step, {}), u)

    def mean(value: Any) -> Any:  # token counts stay whole numbers; seconds keep a decimal
        if isinstance(value, int):
            return round(value / len(each))
        if isinstance(value, float):
            return round(value / len(each), 1)
        return value

    def share(tokens: dict[str, Any]) -> dict[str, Any]:
        return {k: mean(v) for k, v in tokens.items()}

    return {
        step: {**share(u), "models": {m: share(t) for m, t in u["models"].items()}}
        for step, u in steps.items()
    }


def combine(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Repeated runs of the same bidders as one run. A criterion's verdict is the most common
    one (a tie: the first run's), so one random slip of the AI decides nothing; `runs` keeps
    every run's. Kept strict: a false MET or false NOT_MET in ANY run counts, and pages,
    documents and fields are the worst run's. Cost is the mean per run."""
    if len(runs) == 1:
        return runs[0]
    bidders: dict[str, Any] = {}
    for code, first in runs[0]["bidders"].items():
        each = [run["bidders"][code] for run in runs]
        verdicts = {}
        for criterion, v in first["verdicts"].items():
            gots = [b["verdicts"][criterion]["got"] for b in each]
            got = Counter(gots).most_common(1)[0][0]
            chosen = next(
                b["verdicts"][criterion] for b in each if b["verdicts"][criterion]["got"] == got
            )
            verdicts[criterion] = {**chosen, "kind": verdict_kind(v["want"], got), "runs": gots}
        bidders[code] = {
            **first,
            "verdicts": verdicts,
            "overall": {
                "want": first["overall"]["want"],
                "got": overall([v["got"] for v in verdicts.values()]),
            },
            "seconds": round(sum(b["seconds"] for b in each) / len(each), 1),
            "usage": _mean_usage([b["usage"] for b in each]),
        }
    totals = summarise(bidders)
    worst = [run["totals"] for run in runs]
    for key in ("false_met", "false_not_met"):
        totals[key] = max(t[key] for t in worst)
    for right, total in (("pages_right", "pages"), ("documents_exact", "documents"),
                         ("fields_right", "fields")):  # fmt: skip
        poorest = min(worst, key=lambda t: t[right] / max(t[total], 1))
        totals[right], totals[total] = poorest[right], poorest[total]
    totals["each_run"] = [
        {
            k: t[k]
            for k in ("right", "verdicts", "unclear_total", "false_met", "false_not_met", "usd")
        }
        for t in worst
    ]
    return {"run": {**runs[0]["run"], "repeats": len(runs)}, "bidders": bidders, "totals": totals}


def run_path(name: str) -> Path:
    return RUNS / f"{Path(name).stem}.json"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(
        description="End-to-end AI quality test (see the module docstring)."
    )
    parser.add_argument("bidders", nargs="*", default=["B1", "B2", "B3", "B4", "B5"])
    parser.add_argument("--save", help="keep the run as samples/eval-runs/<name>.json")
    parser.add_argument("--compare", help="a kept run to compare with, e.g. baseline")
    parser.add_argument("--parallel", type=int, default=2, help="bidders at once (default 2)")
    parser.add_argument(
        "--flex",
        action="store_true",
        help="OpenAI's flex tier, as background jobs use it (Claude has none)",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=3,
        help="runs, one after another; each verdict is the most common one (default 3)",
    )
    args = parser.parse_args()
    if get_settings().ai_provider not in EXTERNAL_PROVIDERS:
        raise SystemExit(
            "Set AI_PROVIDER=anthropic (or openai) and its key to run this, e.g.\n"
            "  AI_PROVIDER=anthropic python -m app.ai.evaluate_pipeline"
        )
    baseline = None
    if args.compare:
        path = run_path(args.compare)
        if not path.exists():
            raise SystemExit(f"No kept run {path}")
        baseline = json.loads(path.read_text(encoding="utf-8"))

    llm = make_client(flex=args.flex)

    async def repeated() -> list[dict[str, Any]]:  # one event loop: the client is bound to it
        return [
            await evaluate(llm, args.bidders, args.parallel, args.save)
            for _ in range(max(args.repeat, 1))
        ]

    run = combine(asyncio.run(repeated()))
    problems = gate(run, baseline)
    run["gate"] = {"passed": not problems, "problems": problems}
    print(report(run, baseline, problems))
    if args.save:
        RUNS.mkdir(parents=True, exist_ok=True)
        run_path(args.save).write_text(
            json.dumps(run, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
        print(f"\nSaved {run_path(args.save).relative_to(REPO_ROOT)}")
    raise SystemExit(0 if not problems else 1)


if __name__ == "__main__":
    main()
