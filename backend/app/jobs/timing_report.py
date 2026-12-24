"""Where the time goes after an upload: the job records, timed.

    make ai-timing                 the last 7 days
    make ai-timing DAYS=1          the last day

Every job row keeps when it was created (queued), started and finished. From those:
- per kind of job: how long jobs waited in the queue, and how long they ran;
- per uploaded bidder file: from upload to "documents ready" (the last reading job done), in
  stages: inspect, labelling (find_parts), reading (one job per document found);
- the AI calls' seconds per step, from `jobs.result["ai_usage"]` (app/ai/usage.py).

Only finished chains count: a file still being read is left out until it is done.
"""

import argparse
import asyncio
import statistics
import sys
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select

from app.core.db import dispose_engine, get_session_factory
from app.models import Document, Job, JobStatus

INSPECT, FIND, READ = "document.inspect", "document.find_parts", "document.extract"
DONE = (JobStatus.SUCCEEDED, JobStatus.FAILED)


@dataclass(frozen=True)
class Timed:
    """One job, as far as timing goes."""

    kind: str
    document: str | None
    created: datetime
    started: datetime | None
    finished: datetime | None
    done: bool
    ai_seconds: dict[str, float]

    @property
    def wait(self) -> float | None:
        return (self.started - self.created).total_seconds() if self.started else None

    @property
    def run(self) -> float | None:
        if self.started and self.finished:
            return (self.finished - self.started).total_seconds()
        return None


def timed(job: Job) -> Timed:
    steps = ((job.result or {}).get("ai_usage") or {}).get("steps") or {}
    return Timed(
        kind=job.kind,
        document=job.payload.get("document_id"),
        created=job.created_at,
        started=job.started_at,
        finished=job.finished_at,
        done=job.status in DONE,
        ai_seconds={step: float(u.get("seconds", 0.0)) for step, u in steps.items()},
    )


def by_kind(jobs: Iterable[Timed]) -> dict[str, dict[str, list[float]]]:
    """kind -> {"wait": [...], "run": [...]} in seconds, for finished jobs."""
    kinds: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"wait": [], "run": []})
    for job in jobs:
        if job.wait is not None and job.run is not None:
            kinds[job.kind]["wait"].append(job.wait)
            kinds[job.kind]["run"].append(job.run)
    return dict(kinds)


def uploads(jobs: list[Timed], part_of: dict[str, str]) -> list[dict[str, Any]]:
    """One row per uploaded file whose reading has finished: upload -> documents ready.

    `part_of`: document id -> the file it was cut from (a document found inside a file).
    """
    of: dict[str, list[Timed]] = defaultdict(list)
    for job in jobs:
        if job.document:
            of[part_of.get(job.document, job.document)].append(job)
    rows = []
    for file, chain in of.items():
        inspect = next((j for j in chain if j.kind == INSPECT), None)
        reads = [j for j in chain if j.kind == READ]
        if inspect is None or not reads or not all(j.done and j.finished for j in chain):
            continue
        find = next((j for j in chain if j.kind == FIND), None)
        ready = max(j.finished for j in reads if j.finished)
        labelled = find.finished if find and find.finished else inspect.finished
        ai: dict[str, float] = defaultdict(float)
        for job in chain:
            for step, seconds in job.ai_seconds.items():
                ai[step] += seconds
        rows.append(
            {
                "file": file,
                "uploaded": inspect.created,
                "total": (ready - inspect.created).total_seconds(),
                "inspect": (inspect.finished - inspect.created).total_seconds()
                if inspect.finished
                else 0.0,
                "labelling": (find.finished - find.created).total_seconds()
                if find and find.finished
                else 0.0,
                "labelling_wait": (find.wait or 0.0) if find else 0.0,
                "reading": (ready - labelled).total_seconds() if labelled else 0.0,
                "reading_jobs": len(reads),
                "reading_wait": max(j.wait or 0.0 for j in reads),
                "ai_seconds": dict(ai),
            }
        )
    return sorted(rows, key=lambda r: r["uploaded"])


def _spread(values: list[float]) -> str:
    if not values:
        return "-"
    ordered = sorted(values)
    p90 = ordered[min(len(ordered) - 1, round(0.9 * (len(ordered) - 1)))]
    return f"{statistics.median(ordered):6.1f} {p90:6.1f} {ordered[-1]:6.1f}"


def report(jobs: list[Timed], part_of: dict[str, str], days: int) -> str:
    lines = [f"Job timings, the last {days} day(s). Seconds: median, 90th percentile, max.", ""]
    kinds = by_kind(jobs)
    lines.append(f"  {'job kind':<28} {'jobs':>5}   {'waiting in queue':>20}   {'running':>20}")
    for kind, t in sorted(kinds.items()):
        lines.append(
            f"  {kind:<28} {len(t['run']):>5}   {_spread(t['wait']):>20}   {_spread(t['run']):>20}"
        )
    files = uploads(jobs, part_of)
    lines += ["", f"Uploaded bidder files, upload -> documents ready: {len(files)} file(s)"]
    if files:
        for label, key in (
            ("upload -> ready", "total"),
            ("  inspect (incl. queue)", "inspect"),
            ("  labelling (incl. queue)", "labelling"),
            ("    of which queue", "labelling_wait"),
            ("  reading (after labelling)", "reading"),
            ("    longest queue wait", "reading_wait"),
        ):
            lines.append(f"  {label:<30} {_spread([f[key] for f in files])}")
        lines += ["", "  the last files:"]
        for f in files[-10:]:
            ai = ", ".join(f"{s} {v:.0f}s" for s, v in sorted(f["ai_seconds"].items()))
            lines.append(
                f"    {f['uploaded']:%Y-%m-%d %H:%M}  {f['total']:6.1f}s  "
                f"labelling {f['labelling']:5.1f}s, reading {f['reading']:5.1f}s "
                f"({f['reading_jobs']} documents)  AI calls: {ai or '-'}"
            )
    return "\n".join(lines)


async def load(days: int) -> tuple[list[Timed], dict[str, str]]:
    since = datetime.now(UTC) - timedelta(days=days)
    async with get_session_factory()() as session:
        rows = (await session.scalars(select(Job).where(Job.created_at >= since))).all()
        jobs = [timed(job) for job in rows]
        ids = {uuid.UUID(j.document) for j in jobs if j.document}
        parts = await session.execute(
            select(Document.id, Document.part_of).where(
                Document.part_of.is_not(None), or_(Document.id.in_(ids), Document.part_of.in_(ids))
            )
        )
        part_of = {str(child): str(parent) for child, parent in parts.all()}
    await dispose_engine()
    return jobs, part_of


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    jobs, part_of = asyncio.run(load(args.days))
    sys.stdout.write(report(jobs, part_of, args.days) + "\n")


if __name__ == "__main__":
    main()
