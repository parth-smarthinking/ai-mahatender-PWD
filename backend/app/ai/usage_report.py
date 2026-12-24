"""How much the AI has cost: the usage every background job recorded, added up.

    make ai-usage                 the last 30 days
    make ai-usage DAYS=7          the last 7 days

Reads `jobs.result["ai_usage"]` (written by app/jobs/runner.py) and prints totals per job
kind, per pipeline step and per tender, with an estimated price (app/ai/usage.py PRICES; check
them against the provider's price page). Failed jobs count too: they may have paid for calls.

Not included: AI calls made during a web request instead of a job (reading a tender notice for
the checklist, the similar-work judgement when an evaluation runs, tender drafting, speech to
text). They are only in the API logs ("llm call ...").
"""

import argparse
import asyncio
import sys
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.usage import PRICES_VERSION, add_usage, estimate
from app.core.db import dispose_engine, get_session_factory
from app.models import Bid, Document, Job, Tender


def add_up(jobs: list[tuple[str, dict[str, Any], str | None]]) -> dict[str, Any]:
    """(job kind, ai_usage, tender) rows -> totals overall, per kind, per step, per tender."""
    totals: dict[str, Any] = {"jobs": 0}
    kinds: dict[str, dict[str, Any]] = defaultdict(lambda: {"jobs": 0})
    steps: dict[str, dict[str, Any]] = defaultdict(dict)
    tenders: dict[str, dict[str, Any]] = defaultdict(lambda: {"jobs": 0})
    for kind, usage, tender in jobs:
        totals["jobs"] += 1
        add_usage(totals, usage)
        kinds[kind]["jobs"] += 1
        add_usage(kinds[kind], usage)
        tenders[tender or "(no tender)"]["jobs"] += 1
        add_usage(tenders[tender or "(no tender)"], usage)
        for step, tokens in (usage.get("steps") or {}).items():
            add_usage(steps[step], tokens)
    return {"totals": totals, "kinds": dict(kinds), "steps": dict(steps), "tenders": dict(tenders)}


async def _tender_of_jobs(session: AsyncSession, jobs: list[Job]) -> dict[uuid.UUID, str | None]:
    """Each job's tender reference, from what its payload names: a tender, a bid or a file."""

    def ids(key: str) -> set[uuid.UUID]:
        return {uuid.UUID(str(j.payload[key])) for j in jobs if j.payload.get(key)}

    async def pairs(query: Any) -> dict[uuid.UUID, Any]:
        return {key: value for key, value in (await session.execute(query)).all()}

    bid_tender = await pairs(select(Bid.id, Bid.tender_id).where(Bid.id.in_(ids("bid_id"))))
    doc_tender = await pairs(
        select(Document.id, Document.tender_id).where(Document.id.in_(ids("document_id")))
    )
    tender_ids = ids("tender_id") | set(bid_tender.values()) | set(doc_tender.values())
    references = await pairs(
        select(Tender.id, Tender.reference_no).where(Tender.id.in_(tender_ids))
    )
    found: dict[uuid.UUID, str | None] = {}
    for job in jobs:
        p = job.payload
        tender_id = (
            (uuid.UUID(str(p["tender_id"])) if p.get("tender_id") else None)
            or (bid_tender.get(uuid.UUID(str(p["bid_id"]))) if p.get("bid_id") else None)
            or (doc_tender.get(uuid.UUID(str(p["document_id"]))) if p.get("document_id") else None)
        )
        found[job.id] = references.get(tender_id) if tender_id else None
    return found


async def collect(session: AsyncSession, since: datetime) -> dict[str, Any]:
    query = select(Job).where(Job.created_at >= since, Job.result.has_key("ai_usage"))
    jobs = list(await session.scalars(query))
    tenders = await _tender_of_jobs(session, jobs)
    rows = [(j.kind, (j.result or {})["ai_usage"], tenders[j.id]) for j in jobs]
    return add_up(rows)


def _usd(usage: dict[str, Any]) -> str:
    cost = estimate(usage)
    return "?" if cost is None else f"${cost:.4f}"


def _row(name: str, u: dict[str, Any], width: int = 24) -> str:
    cached = u.get("cached_input_tokens", 0)
    share = f"{cached / u['input_tokens']:.0%}" if u.get("input_tokens") else "-"
    return (
        f"  {name[:width]:<{width}} {u.get('jobs', ''):>5} {u.get('calls', 0):>6} "
        f"{u.get('input_tokens', 0):>11,} {share:>7} {u.get('output_tokens', 0):>10,} "
        f"{u.get('reasoning_tokens', 0):>10,} {_usd(u):>10}"
    )


def report(data: dict[str, Any], days: int) -> str:
    head = (
        f"  {'':<24} {'jobs':>5} {'calls':>6} {'input':>11} {'cached':>7} {'output':>10} "
        f"{'reasoning':>10} {'est. USD':>10}"
    )
    t = data["totals"]
    if not t["jobs"]:
        return f"No AI usage recorded by background jobs in the last {days} days."
    lines = [f"AI usage of background jobs, last {days} days (prices {PRICES_VERSION})", ""]
    lines += ["By job kind", head]
    lines += [_row(k, u) for k, u in sorted(data["kinds"].items())]
    lines += ["", "By tender", head]
    lines += [_row(k, u) for k, u in sorted(data["tenders"].items())]
    lines += ["", "By step", head]
    lines += [_row(k, {**u, "jobs": ""}) for k, u in sorted(data["steps"].items())]
    lines += ["", _row("TOTAL", t)]
    return "\n".join(lines)


async def _main(days: int) -> None:
    since = datetime.now(UTC) - timedelta(days=days)
    try:
        async with get_session_factory()() as session:
            data = await collect(session, since)
    finally:
        await dispose_engine()
    print(report(data, days))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description="AI usage recorded by background jobs.")
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()
    asyncio.run(_main(args.days))


if __name__ == "__main__":
    main()
