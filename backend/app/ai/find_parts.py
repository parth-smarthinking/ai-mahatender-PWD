"""What is on every page of a bidder's file?

Each page is read once. The AI says which document it belongs to, and notes what an officer
needs to know from it. Code turns the labels into page ranges; the notes are kept and compared
with the tender's requirements later (app/ai/match.py) without sending the pages again.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterable, Awaitable, Callable, Iterable
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Any

from app.ai.extract import SYSTEM_RULES, _content
from app.ai.llm import Content, Image, LLMClient, LLMError, Text
from app.ai.nit_criteria import _object
from app.ai.pages import TURNS, Page, Seen, halves, turned
from app.ai.tender_requirements import SUBMITTED_ONLY

log = logging.getLogger(__name__)

PAGES_PER_CALL = 8
OWN_TEXT_CHARS = 4000  # a typed page's own text kept as its notes (a dense page is ~3,500)
SEEN_CHARS = 400  # what the pictures of a typed page show, put before its text
CONCURRENCY = 4
NOTHING = "blank_or_separator"  # blank pages, dividers, index pages
OTHER = "technical_other"

QUESTION = """One PDF with many documents of one bidder, scanned one after the other. For EVERY
page below say what kind of document it belongs to and whether it is that document's first page.
Types:
{types}
- {other}: any other document, such as a work order, an income tax return, a balance sheet, a
  degree or any other licence. An income tax return is not pan_details, and a balance sheet
  is not a turnover certificate.
- {nothing}: a blank page, a divider or an index page
title: a few words naming the document as printed on it, for example "Udyam certificate".
If the first page shown continues a document that began before it, first_page is false.
notes: only for the pages named after this; leave notes empty for the others (their own text
is kept instead). For a named page: what it says, for somebody who cannot see it, in at most
120 words. Plain English,
but names, numbers, dates and amounts exactly as printed. Begin with what the paper is, as its
heading says (for example "Affidavit"), then what its text says; the stamps come last. On stamp
paper give its printed value ("Rs. 100 non-judicial stamp paper"), not only the treasury's
stamp. Include, where present: who issued it
and their rank; to which company or person; for which work and tender number; amounts with their
year; dates of issue, payment, completion and validity; what is declared or promised; the rows
of a list (people with qualification, machines, works, years); bank details; and whether a
signature, stamp, seal, notary or QR code is visible. Say if a form is blank.
Write what the page shows, not your opinion of it: do not compare dates, names or figures, and
do not say what looks wrong, missing or suspicious. The officer's checks do that.
seen: only for the typed pages named after this; empty for all others.
readable: false if an important part of the page is too faint or cut off to read."""


ZOOM = """Page {page} of a bidder's file ({title}) was hard to read as one picture. It is shown
again below in two halves, top then bottom, at more detail; the halves overlap a little.
notes: what the page says, for somebody who cannot see it, in at most 120 words. Plain
English, but names, numbers, dates and amounts exactly as printed: who issued it, to whom, for
which work, amounts with their year, dates, totals, the rows of a list, and whether a
signature, stamp, seal or QR code is visible. Write what the page shows, not your opinion.
readable: false only if something that matters on the page still cannot be read: a name, a
number, a date, an amount or total, or whether it is signed or stamped. A few small figures
you cannot make out in a long table do not make it unreadable when its headings and totals
can be read; say in the notes which figures could not be read.
Write the notes as if you saw the whole page at once: never mention halves.
turn: how the picture must be turned so that its writing is upright: none, clockwise,
anticlockwise or upside_down."""


BOUNDARY = """Page {before} of a bidder's file belongs to this document:
type: {doc_type}
title: {title}
what it says: {notes}

Does page {page}, shown below, continue that same document (more of its text, list, table,
annexure, bill abstract or its signature), or is it a new, separate document (its own heading
or letter, its own date and signatory, about something else)?"""


@dataclass
class Found:
    parts: list[dict[str, Any]] = field(default_factory=list)
    unread: list[int] = field(default_factory=list)
    notes: list[dict[str, Any]] = field(default_factory=list)  # {page, notes, readable}
    read: int = 0  # pages read from the file


def page_notes(found: Found, sha256: str, total: int, read: int | None = None) -> dict[str, Any]:
    """The notes as they are kept with the file (`documents.page_notes`). With them the
    documents found and the pages left without a label (`read`: how many pages were sent),
    so the same file uploaded again can be split without asking the AI
    (app/services/reuse.py)."""
    seen = {n["page"] for n in found.notes}
    unread = [number for number in range(1, total + 1) if number not in seen]
    sent = total if read is None else read
    return {
        "sha256": sha256,
        "pages": found.notes,
        "unread": unread,
        "parts": found.parts,
        "unlabelled": [*found.unread, *range(sent + 1, total + 1)],
    }


def found_again(notes: dict[str, Any]) -> Found:
    """What find_parts found, from notes kept by page_notes()."""
    return Found(notes.get("parts") or [], notes.get("unlabelled") or [], notes["pages"])


def _schema(types: list[str]) -> dict[str, Any]:
    row = _object(
        {
            "page": {"type": "integer"},
            "doc_type": {"type": "string", "enum": [*types, NOTHING]},
            "first_page": {"type": "boolean"},
            "title": {"type": "string"},
            "notes": {"type": "string"},
            "seen": {"type": "string"},
            "readable": {"type": "boolean"},
        }
    )
    return _object({"pages": {"type": "array", "items": row}})


def ranges(labels: dict[int, dict[str, Any]], last: int) -> list[dict[str, Any]]:
    """Page labels -> documents. A missing label ends the document: never bridge a gap."""
    parts: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for number in range(1, last + 1):
        label = labels.get(number)
        if label is None or label["doc_type"] == NOTHING:
            current = None
        elif current and current["doc_type"] == label["doc_type"] and not label["first_page"]:
            current["page_to"] = number
        else:
            current = {
                "doc_type": label["doc_type"],
                "page_from": number,
                "page_to": number,
                "title": " ".join(label["title"].split())[:100],
            }
            parts.append(current)
    return parts


async def _each(pages: Iterable[Page] | AsyncIterable[Page]) -> AsyncGenerator[Page]:
    if not isinstance(pages, AsyncIterable):
        for page in pages:
            yield page
        return
    try:
        async for page in pages:
            yield page
    finally:  # stopped early: stop the drawing too
        close = getattr(pages, "aclose", None)
        if close is not None:
            await close()


# Called after every answer with the page labels so far and how many pages are done.
Progress = Callable[[dict[int, dict[str, Any]], int], Awaitable[None]]


async def find_parts(
    llm: LLMClient,
    pages: Iterable[Page] | AsyncIterable[Page],
    types: dict[str, str],
    progress: Progress | None = None,
) -> Found:
    """`pages` may arrive one by one (app/ai/pages.py stream_pages): each batch is sent as soon
    as it is full, while the later pages are still being drawn."""
    known = {name: text for name, text in types.items() if name != OTHER}
    listing = "\n".join(f"- {name}: {text}" for name, text in known.items())
    question = QUESTION.format(types=listing, other=OTHER, nothing=NOTHING)
    schema = _schema([*known, OTHER])
    limit = asyncio.Semaphore(CONCURRENCY)
    labels: dict[int, dict[str, Any]] = {}
    errors: list[Exception] = []

    async def ask(batch: list[Page]) -> None:
        # The question is the same in every call (cached); only this line and the pages differ.
        need = [page.number for page in batch if not page.own_text]
        # Typed pages with pictures: their text is kept, but not what their pictures show.
        drawn = [page.number for page in batch if page.pictures]
        listed = f"Write notes for pages {', '.join(map(str, need))}" if need else ""
        if drawn:
            listed += (
                f"{'. ' if need else ''}Pages {', '.join(map(str, drawn))} are typed and also"
                " shown as a picture: for them fill in seen, not notes: only what is not in their"
                " text, in at most 40 words: each signature, stamp or seal (with its words), photo,"
                " QR code or handwriting, and where it is (for example beside 'Name and Signature"
                " of Contractor'), or 'no signature, stamp or handwriting' if there is none"
            )
        listed = (
            f"{listed}; leave notes empty for the others."
            if listed
            else "Leave notes empty for every page below."
        )
        listed += (
            " Empty notes say nothing about a page: label every page by what it shows, "
            f"and use {NOTHING} only for a page that is really blank, a divider or an index."
        )
        async with limit:
            try:
                result = await llm.complete_json(
                    system=SYSTEM_RULES,
                    content=[
                        Text(question, cache=True),
                        Text(listed),
                        *_content(batch),
                    ],
                    schema_name="find_document_pages",
                    schema=schema,
                )
            except LLMError as exc:  # e.g. an answer cut off: fewer pages, a shorter answer
                log.warning("pages %s-%s: %s", batch[0].number, batch[-1].number, exc)
                failed: Exception = exc
                result = None
            except Exception as exc:  # the other pages are still useful
                log.exception("could not label pages")
                errors.append(exc)
                return
        if result is None:
            if len(batch) == 1:
                errors.append(failed)
                return
            half = (len(batch) + 1) // 2
            await asyncio.gather(ask(batch[:half]), ask(batch[half:]))
            return
        allowed = {page.number for page in batch}
        for row in result.data["pages"]:
            if row["page"] in allowed:
                labels.setdefault(row["page"], row)
        if progress is not None:
            await progress(labels, len(labels) + len(aside))

    everything: list[Page] = []
    aside: dict[int, int | None] = {}  # blank pages and exact copies: labelled by code, not sent
    sent: list[Page] = []
    seen = Seen()
    asked: list[asyncio.Task[None]] = []
    try:
        async with aclosing(_each(pages)) as each:
            async for page in each:
                everything.append(page)
                if seen.aside(page):
                    aside[page.number] = seen.copy_of(page)
                    continue
                sent.append(page)
                if len(sent) % PAGES_PER_CALL == 0:
                    asked.append(asyncio.create_task(ask(sent[-PAGES_PER_CALL:])))
        if len(sent) % PAGES_PER_CALL:
            asked.append(asyncio.create_task(ask(sent[-(len(sent) % PAGES_PER_CALL) :])))
        await asyncio.gather(*asked)
    finally:  # drawing the pages failed half way: stop the questions, and wait till they stop
        for task in asked:
            task.cancel()
        await asyncio.gather(*asked, return_exceptions=True)
    pages = everything  # from here on: every page read
    if errors and not labels:
        raise errors[0]
    # A typed page's notes are its own words: exact, and nothing for the AI to write. Only
    # what its pictures show (signature, stamp...) comes from the AI, put before the text.
    own = {page.number: page.text for page in pages if page.own_text and page.text}
    pictured: set[int] = set()
    for page in pages:
        label = labels.get(page.number, {})
        shown = " ".join(str(label.get("seen") or label.get("notes") or "").split())
        if page.pictures and page.number in own and shown:
            own[page.number] = f"[Seen on the page: {shown[:SEEN_CHARS]}] {own[page.number]}"
            pictured.add(page.number)

    # A page that may wrongly start a new document is asked about again, the page before given
    # as text. At a batch edge the first answer was a guess (the page before was not shown);
    # inside a batch an annexure with its own heading is often called "other".
    first = dict(labels)  # every question decided on the first answers, not on each other's

    async def check(page: Page) -> int | None:
        async with limit:
            return page.number if await _check_boundary(llm, page, first, labels, own) else None

    async def zoom(page: Page) -> tuple[int, dict[str, Any]] | None:
        async with limit:
            return await _look_closer(llm, page, labels[page.number])

    hard = [  # a picture the AI found hard to read, or wrote nothing about: looked at again
        page  # before a person is asked
        for page in sent
        if page.png is not None
        and not page.own_text
        and page.number in labels
        and (
            not labels[page.number].get("readable", True)
            or not str(labels[page.number].get("notes") or "").strip()
        )
    ]
    joined, closer = await asyncio.gather(
        asyncio.gather(*(check(page) for page in sent[1:])),
        asyncio.gather(*(zoom(page) for page in hard)),
    )
    for number, better in filter(None, closer):
        labels[number] = {**labels[number], **better}
    _carry_on(labels, [number for number in joined if number])
    _label_set_aside(labels, aside)
    unread = [page.number for page in pages if page.number not in labels]
    notes = [
        {
            "page": number,
            "notes": " ".join(own[number].split())[:OWN_TEXT_CHARS]
            if number in own
            else " ".join(str(label.get("notes") or "").split())[:2000],
            # a page without a word about it was not read: never "readable"
            "readable": number in own
            or bool(label.get("readable", True) and str(label.get("notes") or "").strip()),
            "from": "page text and AI"
            if number in pictured
            else "page text"
            if number in own
            else "AI",
        }
        for number, label in sorted(labels.items())
    ]
    return Found(ranges(labels, len(pages)), unread, notes, read=len(pages))


async def read_empty(
    llm: LLMClient, notes: list[dict[str, Any]], picture: Callable[[int], Awaitable[bytes | None]]
) -> int:
    """Read the pages that were left without notes (the connection was lost while they were
    read) once more, and put what they say into `notes`. Returns how many were read now."""
    limit = asyncio.Semaphore(CONCURRENCY)

    async def again(entry: dict[str, Any]) -> bool:
        async with limit:
            png = await picture(entry["page"])
            if png is None:
                return False
            page = Page(entry["page"], "", png)
            look = await _look_closer(llm, page, {"doc_type": "page"})
        if look is None:
            return False
        entry.update(look[1])
        return True

    empty = [entry for entry in notes if not str(entry.get("notes") or "").strip()]
    return sum(await asyncio.gather(*(again(entry) for entry in empty)))


async def _look_closer(
    llm: LLMClient, page: Page, label: dict[str, Any]
) -> tuple[int, dict[str, Any]] | None:
    """A hard-to-read page again, in two halves at more detail: new notes and a new answer to
    "readable". A page scanned sideways or upside down and still hard to read is turned
    upright and looked at once more. A failed call keeps the first reading (still marked
    hard to read)."""
    assert page.png is not None
    title = " ".join(str(label.get("title") or label["doc_type"]).split())[:100]
    look = await _closer(llm, page, page.png, title)
    turn = str(look.get("turn")) if look else ""
    if look and not look["readable"] and turn in TURNS:
        upright = await _closer(llm, page, turned(page.png, turn), title)
        look = upright if upright and upright["readable"] else look
    if look is None:
        return None
    return page.number, {"notes": look["notes"], "readable": look["readable"]}


async def _closer(llm: LLMClient, page: Page, png: bytes, title: str) -> dict[str, Any] | None:
    content: list[Content] = [Text(ZOOM.format(page=page.number, title=title))]
    if page.text:  # an OCR or garbled text layer: what it has may still help
        content.append(Text(f"Its text layer (may be wrong): {page.text[:OWN_TEXT_CHARS]}"))
    content += [Image(half) for half in halves(png)]
    turns = ["none", *TURNS]
    schema = _object(
        {
            "notes": {"type": "string"},
            "readable": {"type": "boolean"},
            "turn": {"type": "string", "enum": turns},
        }
    )
    try:
        result = await llm.complete_json(
            system=SYSTEM_RULES, content=content, schema_name="look_closer", schema=schema
        )
    except Exception:
        log.exception("could not look closer at page %s", page.number)
        return None
    notes = " ".join(str(result.data["notes"]).split())
    if not notes:  # nothing better than the first reading
        return None
    return {**result.data, "notes": notes, "readable": bool(result.data["readable"])}


async def _check_boundary(
    llm: LLMClient,
    page: Page,
    first: dict[int, dict[str, Any]],
    labels: dict[int, dict[str, Any]],
    own: dict[int, str],
) -> bool:
    """Ask again, giving the page before as text, where a page may wrongly start a new
    document: it has the same type as the page before and was called a first page, or it was
    called "other" right after a document of a known type (an annexure or a bill abstract
    often is). True if it continues the page before's document; a failed check keeps the
    first answer. Reads `first` (the labels before any question), changes `labels`."""
    label, before = first.get(page.number), first.get(page.number - 1)
    if not label or not before or before["doc_type"] in (NOTHING, OTHER):
        return False
    same = label["doc_type"] == before["doc_type"] and label["first_page"]
    if not same and label["doc_type"] != OTHER:
        return False
    number = page.number - 1
    notes = own.get(number) or str(before.get("notes") or "")
    question = BOUNDARY.format(
        before=number,
        doc_type=before["doc_type"],
        title=" ".join(str(before.get("title") or "").split()),
        notes=" ".join(notes.split())[:1500] or "(no notes)",
        page=page.number,
    )
    try:
        result = await llm.complete_json(
            system=SYSTEM_RULES,
            content=[Text(question), *_content([page])],
            schema_name="check_document_boundary",
            schema=_object({"continues": {"type": "boolean"}}),
        )
    except Exception:
        log.exception("could not check the document boundary before page %s", page.number)
        return False
    if result.data.get("continues") is not True:
        return False
    labels[page.number] = {**label, "doc_type": before["doc_type"], "first_page": False}
    return True


def _carry_on(labels: dict[int, dict[str, Any]], joined: list[int]) -> None:
    """Pages that continued a joined page ("other", not a first page) join with it."""
    for number in sorted(joined):
        doc_type, after = labels[number]["doc_type"], number + 1
        while (
            (label := labels.get(after)) and label["doc_type"] == OTHER and not label["first_page"]
        ):
            labels[after] = {**label, "doc_type": doc_type}
            after += 1


def _label_set_aside(labels: dict[int, dict[str, Any]], aside: dict[int, int | None]) -> None:
    """Labels for the pages not sent: a blank page is a separator (it ends a document, as
    the AI's own "blank" label does); a copy gets its original's label and notes."""
    for number, original in sorted(aside.items()):
        if original is None:
            labels[number] = {
                "page": number,
                "doc_type": NOTHING,
                "first_page": False,
                "title": "Blank page",
                "notes": "Blank page (found by code; not sent to the AI).",
                "readable": True,
            }
        elif original in labels:  # unread if its original could not be read
            first = labels[original]
            labels[number] = {
                **first,
                "page": number,
                # a copy right after its original continues that document
                "first_page": bool(first["first_page"]) and original != number - 1,
                "notes": f"{first.get('notes') or ''} (Exactly the same page as page {original}.)",
            }


def type_list(names: dict[str, str], technical: set[str]) -> dict[str, str]:
    """Every type a bidder's document can have, with words the AI understands."""
    extra = {name: SUBMITTED_ONLY.get(name, name.replace("_", " ")) for name in sorted(technical)}
    return {**extra, **names}
