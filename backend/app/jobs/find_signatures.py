"""Job "document.signatures": find the handwritten signatures in a bidder's file.

Runs by itself after the words of the pages are read, and when the officer asks for it. No AI
call: nothing leaves the computer. Every signature found waits for an officer; one that is
almost the same as a signature approved before passes with it (app/services/signature_review.py).
Run again, it keeps what the officer decided.
"""

import asyncio
import io
import uuid
from dataclasses import dataclass
from itertools import batched
from typing import Any

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.jobs.context import JobContext
from app.jobs.inspect_document import read_stored
from app.models import BidSignature, Document, Job, JobStatus, SignatureStatus, SignerSide
from app.services.highlights import Word, text_words
from app.services.page_words import SHOWN, saved_words
from app.services.signature_review import SHOWN as ALIKE
from app.services.signature_review import pass_on, side_of, signatures_of
from app.services.signatures import (
    Picture,
    draw_page,
    find_signatures,
    likeness,
    strokes_of,
)

KIND = "document.signatures"
PAGES_AT_ONCE = 3
PAIRS_AT_ONCE = 200
MARGIN = 12  # pixels of the page around a signature in its picture
PICTURE_WIDTH = 480


async def find_signatures_after(ctx: JobContext, document: Document) -> None:
    """Start it for a bidder's file, unless that was done before or is going on."""
    if document.bid_id is None or document.content_type not in SHOWN:
        return
    before = select(Job.id).where(
        Job.kind == KIND,
        Job.status != JobStatus.FAILED,
        Job.payload["document_id"].astext == str(document.id),
    )
    if await ctx.session.scalar(before.limit(1)) is None:
        ctx.start_after(KIND, {"document_id": str(document.id)})


@dataclass
class _New:
    page: int
    box: list[float]
    label: str
    side: SignerSide
    picture: bytes
    strokes: Picture


def _look(data: bytes, content_type: str, page: int, words: list[Word], notes: str) -> list[_New]:
    rgb = draw_page(data, content_type, page)
    if rgb is None:
        return []
    if content_type == "application/pdf":
        words = words + text_words(data, page)
    height, width = rgb.shape[:2]
    text = " ".join(w.text for w in words)
    out = []
    for f in find_signatures(rgb, words, notes):
        top, left = max(0, f.y - MARGIN), max(0, f.x - MARGIN)
        cut = Image.fromarray(rgb[top : f.y + f.h + MARGIN, left : f.x + f.w + MARGIN])
        cut.thumbnail((PICTURE_WIDTH, PICTURE_WIDTH))
        jpeg = io.BytesIO()
        cut.save(jpeg, "JPEG", quality=85)
        shares = (f.x / width, f.y / height, (f.x + f.w) / width, (f.y + f.h) / height)
        box = [round(share, 5) for share in shares]
        label = f.label.strip(" .,:;()")[:60]
        out.append(_New(page, box, label, side_of(label, text), jpeg.getvalue(), strokes_of(f.ink)))
    return out


def _png(strokes: Picture) -> bytes:
    out = io.BytesIO()
    Image.fromarray(strokes * 255).convert("1").save(out, "PNG", optimize=True)
    return out.getvalue()


def _strokes(png: bytes) -> Picture:
    with Image.open(io.BytesIO(png)) as image:
        return np.asarray(image.convert("L")).astype(np.uint8) // 255


def _overlap(a: list[float], b: list[float]) -> bool:
    """The same place on the page: more than 40% of the smaller box."""
    across, down = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    smaller = min((x[2] - x[0]) * (x[3] - x[1]) for x in (a, b))
    return across > 0 and down > 0 and across * down > 0.4 * smaller


async def find_signatures_job(ctx: JobContext) -> dict[str, Any]:
    file = await ctx.session.get(Document, uuid.UUID(ctx.job.payload["document_id"]))
    if file is None or file.bid_id is None or file.content_type not in SHOWN:
        return {"skipped": "no pages to look at"}
    file_id, bid_id, kind = file.id, file.bid_id, file.content_type
    await ctx.session.refresh(file, ["page_notes"])
    noted = file.page_notes or {}
    current = noted.get("pages") or [] if noted.get("sha256") == file.sha256 else []
    notes = {n["page"]: str(n.get("notes") or "") for n in current if "page" in n}
    words: dict[int, list[Word]] = {}
    for (page, _), said in (await saved_words(ctx.session, file.sha256)).items():
        words.setdefault(page, []).extend(said)
    data = await read_stored(ctx, file)
    pages = int(file.quality.get("pages") or 1)
    await ctx.session.commit()  # no open transaction while the pages are searched

    new: list[_New] = []
    for some in batched(range(1, pages + 1), PAGES_AT_ONCE):
        found = await asyncio.gather(
            *(
                asyncio.to_thread(_look, data, kind, n, words.get(n, []), notes.get(n, ""))
                for n in some
            )
        )
        new += [one for page in found for one in page]
        await ctx.show(80 * some[-1] // pages, {"pages": some[-1], "total": pages})
    return await _save(ctx, bid_id, file_id, pages, new)


async def _save(
    ctx: JobContext, bid_id: uuid.UUID, file_id: uuid.UUID, pages: int, new: list[_New]
) -> dict[str, Any]:
    """Compare them with each other and with the ones known already, then save."""
    session = ctx.session
    saved = await session.execute(
        select(BidSignature.id, BidSignature.strokes).where(BidSignature.bid_id == bid_id)
    )
    known = {one: _strokes(png) for one, png in saved}
    await session.commit()
    ids = [uuid.uuid4() for _ in new]
    alike: dict[uuid.UUID, dict[str, float]] = {}
    drawn = [*known.items(), *((ids[n], one.strokes) for n, one in enumerate(new))]
    pairs = [
        (drawn[i], drawn[j]) for i in range(len(known), len(drawn)) for j in range(i)
    ]  # every new one with all before it

    def compare(some: Any) -> list[tuple[uuid.UUID, uuid.UUID, float]]:
        rows = ((a, b, likeness(x, y, ALIKE)) for (a, x), (b, y) in some)
        return [(a, b, round(value, 3)) for a, b, value in rows if value >= ALIKE]

    done = 0
    for some in batched(pairs, PAIRS_AT_ONCE):
        for a, b, value in await asyncio.to_thread(compare, some):
            alike.setdefault(a, {})[str(b)] = value
            alike.setdefault(b, {})[str(a)] = value
        done += len(some)
        await ctx.show(80 + 19 * done // len(pairs), {"pages": pages, "total": pages})

    # From here on the bid is locked: an officer may be deciding at this moment.
    rows = await signatures_of(session, bid_id, lock=True)
    kept = [r for r in rows if r.document_id != file_id or r.decided_at]
    for row in rows:
        if row not in kept:
            await session.delete(row)
    decided = [r for r in kept if r.document_id == file_id]
    for own_id, one in zip(ids, new, strict=True):
        if any(r.page == one.page and _overlap(r.box, one.box) for r in decided):
            continue
        kept.append(
            BidSignature(
                id=own_id,
                bid_id=bid_id,
                document_id=file_id,
                page=one.page,
                box=one.box,
                label=one.label,
                side=one.side,
                picture=one.picture,
                strokes=_png(one.strokes),
                alike={},
                status=SignatureStatus.REVIEW,
            )
        )
    there = {str(r.id) for r in kept}
    for row in kept:
        scores = {**row.alike, **alike.get(row.id, {})}
        row.alike = {other: score for other, score in scores.items() if other in there}
    try:
        # Without matched_id first: it may name a row that is saved in the same moment.
        session.add_all(kept)
        await session.flush()
    except IntegrityError:  # the file was deleted while it was searched
        await session.rollback()
        return {"skipped": "the file was deleted"}
    pass_on(kept)
    return {"pages": pages, "found": sum(r.document_id == file_id for r in kept)}
