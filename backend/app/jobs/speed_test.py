"""Time one test bid through the real system: upload -> documents ready.

    python ../tools/generate_samples.py --large 100 --scan    (once: makes the test bid)
    make speed-test FILE=B1-100-scanned

The file is uploaded as the upload screen does it (stored, a document row, an inspect job on
the queue); the running worker does the rest. Then: how long each stage took, whether every
document was found at its page, and the AI cost. The throwaway tender, company and bid are
removed afterwards (--keep to look at them in the app).

Needs the stack running with the AI on in the worker (AI_PROVIDER=anthropic or openai, and
AI_BIDDER_DOCUMENTS=true for the worker). Every run is read fresh: the file gets a unique
fingerprint, so nothing is reused from an earlier run. Costs real money (a few US cents for 100
typed pages, more for scans).
"""

import argparse
import asyncio
import hashlib
import io
import json
import sys
import time
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import delete, or_, select

from app.ai.evaluate_samples import true_type
from app.ai.usage import add_usage, estimate
from app.core.config import REPO_ROOT, get_settings
from app.core.db import dispose_engine, get_session_factory
from app.jobs.timing_report import by_kind, timed, uploads
from app.models import Bid, Company, Department, Document, Job, JobStatus, Tender
from app.services.jobs import CeleryJobQueue, new_job
from app.services.storage import Storage

LARGE = REPO_ROOT / "samples/synthetic/large"
PDF = "application/pdf"
WAITING = (JobStatus.QUEUED, JobStatus.RUNNING)


async def upload(data: bytes, name: str) -> tuple[uuid.UUID, uuid.UUID]:
    """A throwaway tender, company and bid with this file uploaded: (tender, file).
    Mirrors app/services/document_upload.py store_upload."""
    storage = Storage()
    async with get_session_factory()() as session:
        department = await session.scalar(select(Department).limit(1))
        if department is None:
            raise SystemExit("No department: run `make seed` first.")
        stamp = uuid.uuid4().hex[:8]
        tender = Tender(
            department_id=department.id,
            reference_no=f"SPEED-TEST-{stamp}",
            title=f"Speed test {name} ({datetime.now(UTC):%Y-%m-%d %H:%M})",
            work_category="pwd_electrical",
            estimated_cost=Decimal("10000000"),
        )
        company = Company(name=f"Speed test bidder {stamp}")
        session.add_all([tender, company])
        await session.flush()
        bid = Bid(tender_id=tender.id, company_id=company.id)
        session.add(bid)
        await session.flush()
        document_id = uuid.uuid4()
        key = f"tenders/{tender.id}/bids/{bid.id}/{document_id}.pdf"
        await asyncio.to_thread(storage.put, key, io.BytesIO(data), PDF)
        session.add(
            Document(
                id=document_id,
                tender_id=tender.id,
                bid_id=bid.id,
                original_filename=f"{name}.pdf",
                storage_key=key,
                content_type=PDF,
                size_bytes=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
        job = new_job(session, "document.inspect", {"document_id": str(document_id)})
        await session.commit()
    CeleryJobQueue().enqueue(job.id)
    return tender.id, document_id


async def family(document_id: uuid.UUID) -> tuple[list[Job], list[Document]]:
    """The file, the documents found in it, and every job about them, as one snapshot: the
    labelling job's commit (documents found + reading jobs) is seen whole or not at all."""
    async with get_session_factory()() as session:
        await session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        documents = list(
            (
                await session.scalars(
                    select(Document).where(
                        or_(Document.id == document_id, Document.part_of == document_id)
                    )
                )
            ).all()
        )
        ids = [str(d.id) for d in documents]
        jobs = list(
            (await session.scalars(select(Job).where(Job.payload["document_id"].astext.in_(ids))))
            .unique()
            .all()
        )
    return jobs, documents


async def wait_until_read(document_id: uuid.UUID, limit: float) -> tuple[list[Job], list[Document]]:
    started = time.perf_counter()
    while True:
        jobs, documents = await family(document_id)
        kinds = {j.kind for j in jobs}
        busy = [j for j in jobs if j.status in WAITING]
        labelled = "document.find_parts" not in kinds or any(
            j.kind == "document.find_parts" and j.status not in WAITING for j in jobs
        )
        if jobs and labelled and not busy and "document.inspect" in kinds:
            return jobs, documents
        if time.perf_counter() - started > limit:
            raise SystemExit(f"Not done after {limit:.0f} s: is the worker running?")
        sys.stdout.write(f"\r  waiting: {len(busy)} job(s) queued or running   ")
        sys.stdout.flush()
        await asyncio.sleep(2)


def split_check(golden: dict[str, Any], file: Document) -> list[str]:
    """Each test document: found as its own document, of the right type, at its page?"""
    found = file.quality.get("found_parts") or []
    lines = []
    for expected in golden["documents"]:
        doc_type, page = true_type(Path(expected["file"])), expected["page"]
        hit = [p for p in found if p["page_from"] <= page <= p["page_to"]]
        if not hit:
            lines.append(f"  MISSED  {doc_type} on page {page}: no document found there")
        elif hit[0]["doc_type"] != doc_type or hit[0]["page_from"] != page:
            got = f"{hit[0]['doc_type']} pages {hit[0]['page_from']}-{hit[0]['page_to']}"
            lines.append(f"  WRONG   {doc_type} on page {page}: found {got}")
        else:
            lines.append(f"  ok      {doc_type} on page {page}")
    return lines


def report(golden: dict[str, Any], jobs: list[Job], documents: list[Document], file_id: str) -> str:
    file = next(d for d in documents if str(d.id) == file_id)
    part_of = {str(d.id): str(d.part_of) for d in documents if d.part_of}
    rows = uploads([timed(j) for j in jobs], part_of)
    usage: dict[str, Any] = {}
    for job in jobs:
        add_usage(usage, (job.result or {}).get("ai_usage") or {})
    failed = [j for j in jobs if j.status is JobStatus.FAILED]
    lines = [
        "",
        f"=== {golden['pages']} pages, {'scanned' if golden['scanned'] else 'typed'}; "
        f"{get_settings().ai_bidder_max_pages} pages read at most",
    ]
    if rows:
        r = rows[0]
        lines += [
            f"  upload -> documents ready   {r['total']:6.1f} s",
            f"    inspect (incl. queue)     {r['inspect']:6.1f} s",
            f"    labelling (incl. queue)   {r['labelling']:6.1f} s"
            f" (queue {r['labelling_wait']:.1f} s)",
            f"    reading                   {r['reading']:6.1f} s ({r['reading_jobs']} documents,"
            f" longest queue wait {r['reading_wait']:.1f} s)",
        ]
    for kind, t in sorted(by_kind(timed(j) for j in jobs).items()):
        lines.append(
            f"  {kind:<22} {len(t['run']):>3} job(s), longest wait {max(t['wait']):5.1f} s, "
            f"longest run {max(t['run']):5.1f} s"
        )
    unread = file.quality.get("unread_pages") or []
    lines += ["", "  documents found:", *split_check(golden, file)]
    if unread:
        lines.append(f"  pages not labelled: {len(unread)} (from page {min(unread)})")
    usd = estimate(usage)
    lines += [
        "",
        f"  AI: {usage.get('calls', 0)} calls, calls' seconds added up "
        f"{usage.get('seconds', 0):.0f}, est. {'?' if usd is None else f'${usd:.4f}'}",
    ]
    lines += [f"  FAILED job {j.kind}: {(j.error or '')[:200]}" for j in failed]
    return "\n".join(lines)


async def remove(tender_ids: list[uuid.UUID]) -> int:
    """Delete these throwaway tenders: their jobs, files, bids and companies. (The audit log
    keeps its entries: it is insert-only by design.)"""
    async with get_session_factory()() as session:
        documents = list(
            (await session.execute(
                select(Document.id, Document.storage_key).where(Document.tender_id.in_(tender_ids))
            )).all()
        )  # fmt: skip
        companies = list(
            await session.scalars(select(Bid.company_id).where(Bid.tender_id.in_(tender_ids)))
        )
        ids = [str(d) for d, _ in documents]
        await session.execute(delete(Job).where(Job.payload["document_id"].astext.in_(ids)))
        await session.execute(delete(Tender).where(Tender.id.in_(tender_ids)))  # bids, files
        await session.execute(delete(Company).where(Company.id.in_(companies)))
        await session.commit()
    for key in {key for _, key in documents}:
        await asyncio.to_thread(Storage().delete, key)
    return len(tender_ids)


async def clean() -> None:
    """Remove what interrupted runs left behind."""
    async with get_session_factory()() as session:
        left = list(
            (await session.scalars(
                select(Tender.id).where(Tender.reference_no.like("SPEED-TEST-%"))
            )).all()
        )  # fmt: skip
    sys.stdout.write(f"removed {await remove(left)} speed-test tender(s)\n")
    await dispose_engine()


async def run(name: str, keep: bool, limit: float) -> None:
    path = LARGE / f"{name}.pdf"
    if not path.exists():
        raise SystemExit(f"{path} not found: make it with tools/generate_samples.py --large")
    golden = json.loads(path.with_suffix(".json").read_text())
    data = path.read_bytes() + f"\n% speed test {uuid.uuid4()}\n".encode()  # read fresh
    tender_id, file_id = await upload(data, name)
    sys.stdout.write(f"uploaded {name} ({len(data) / 1e6:.1f} MB)\n")
    try:
        jobs, documents = await wait_until_read(file_id, limit)
        sys.stdout.write("\r" + report(golden, jobs, documents, str(file_id)) + "\n")
    finally:
        if not keep:
            await remove([tender_id])
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "file", nargs="?", help="a test bid in samples/synthetic/large, e.g. B1-100-scanned"
    )
    parser.add_argument("--clean", action="store_true", help="remove leftovers of earlier runs")
    parser.add_argument("--keep", action="store_true", help="keep the tender to look at it")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds to wait at most")
    args = parser.parse_args()
    if args.clean:
        asyncio.run(clean())
    elif args.file:
        asyncio.run(run(args.file, args.keep, args.timeout))
    else:
        parser.error("name a test bid, or --clean")


if __name__ == "__main__":
    main()
