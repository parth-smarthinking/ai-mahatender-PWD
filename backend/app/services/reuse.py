"""Reuse an AI reading of the very same file instead of paying for it again.

The same file often comes more than once: a bidder's pre-check and then the official bid, a
re-upload, a licence sent with every tender. Before a file is read, we look for another
document with the same bytes (sha256) that was already read **in exactly the same way**, and
copy its reading.

"The same way" is a reading key: a hash of everything the reading depends on (the file, the
page range, the type label, the model and its settings, the document types, and the source of
the AI reading code). Change any of them and the key changes, so the file is read again: a
reused reading is always what reading it now would give (apart from the AI's own randomness).

Only the AI's reading is copied (`extracted`, `page_notes`), never what an officer reviewed or
confirmed. The reading comes from the file's bytes alone, so copying it shows nothing the file
itself does not.

When an officer deletes a file, its readings are kept in `saved_readings` under their keys:
the same file is often uploaded again. The comparison of a bidder's files with the checklist
(app/jobs/check_bid.py) is kept there too, under a key of everything the AI was given.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.match import Matching, NotedPage, Requirement
from app.core.config import get_settings
from app.models import Document, SavedReading

KEY = "reading"  # where the key is kept: extracted["reading"], page_notes["reading"]
REUSED = "reused_from"  # the document a copied reading came from
SAVED = "saved"  # ... or this, if that document was deleted

# The code that turns a file into a reading: prompts, schemas, page rendering, the AI call.
# Any change to these files (even a comment) means a new key: safe, it only costs a re-read.
_AI = Path(__file__).resolve().parent.parent / "ai"
READING_CODE = (
    "doc_types.py",
    "extract.py",
    "find_parts.py",
    "llm.py",
    "nit_criteria.py",
    "pages.py",
    "tender_requirements.py",
)
# The code that compares the notes with the checklist (its answers depend on the notes too,
# and those are part of the key).
CHECKING_CODE = ("llm.py", "match.py", "pages.py", "second_look.py")


@lru_cache
def code_fingerprint() -> str:
    digest = hashlib.sha256()
    for name in READING_CODE:
        digest.update(name.encode())
        digest.update((_AI / name).read_bytes())
    digest.update((get_settings().domain_dir / "document_types.yaml").read_bytes())
    return digest.hexdigest()


def reading_key(kind: str, sha256: str, **inputs: Any) -> str:
    """The key of one kind of reading ("extract", "notes") of a file with these inputs."""
    s = get_settings()
    everything = {
        "kind": kind,
        "sha256": sha256,
        "inputs": inputs,
        "model": s.ai_model,
        "reasoning_effort": s.ai_reasoning_effort,
        "code": code_fingerprint(),
    }
    return hashlib.sha256(json.dumps(everything, sort_keys=True, default=str).encode()).hexdigest()


def extraction_key(document: Document, force_label: bool) -> str:
    s = get_settings()
    return reading_key(
        "extract",
        document.sha256,
        page_from=document.page_from,
        page_to=document.page_to,
        label=document.doc_type,
        force_label=force_label,
        max_pages=s.ai_max_pages,
        low_confidence=s.ai_low_confidence,
        hard_model=s.ai_model_second_reading if s.ai_read_twice else None,
    )


def notes_key(document: Document, types: dict[str, str]) -> str:
    return reading_key(
        "notes", document.sha256, max_pages=get_settings().ai_bidder_max_pages, types=types
    )


async def reused_extraction(
    session: AsyncSession, document: Document, key: str
) -> dict[str, Any] | None:
    """A copy of another document's facts read with this key, or None."""
    row = (
        await session.execute(
            select(Document.id, Document.extracted)
            .where(
                Document.sha256 == document.sha256,
                Document.id != document.id,
                Document.extracted[KEY].astext == key,
            )
            .order_by(Document.created_at)
            .limit(1)
        )
    ).first()
    if row is None:
        saved = await _saved(session, key)
        return None if saved is None else {**saved, REUSED: SAVED}
    source, extracted = row
    return {**extracted, REUSED: str(source)}


async def reused_notes(
    session: AsyncSession, document: Document, key: str
) -> dict[str, Any] | None:
    """A copy of another document's page notes read with this key, or None."""
    row = (
        await session.execute(
            select(Document.id, Document.page_notes)
            .where(
                Document.sha256 == document.sha256,
                Document.id != document.id,
                Document.page_notes[KEY].astext == key,
            )
            .order_by(Document.created_at)
            .limit(1)
        )
    ).first()
    if row is None:
        saved = await _saved(session, key)
        return None if saved is None else {**saved, REUSED: SAVED}
    source, notes = row
    return None if notes is None else {**notes, REUSED: str(source)}


async def _saved(session: AsyncSession, key: str) -> dict[str, Any] | None:
    query = select(SavedReading.reading).where(SavedReading.key == key)
    reading: dict[str, Any] | None = (await session.scalars(query)).first()
    return reading


async def keep(session: AsyncSession, key: str, reading: dict[str, Any]) -> None:
    """Save a reading under its key; the caller commits."""
    row = insert(SavedReading).values(key=key, reading=reading)
    await session.execute(
        row.on_conflict_do_update(
            index_elements=[SavedReading.key],
            set_={"reading": row.excluded.reading, "updated_at": func.now()},
        )
    )


async def keep_readings(session: AsyncSession, documents: list[Document]) -> None:
    """Before these files are deleted: keep what the AI read in them."""
    for document in documents:
        await session.refresh(document, ["page_notes"])
        for reading in (document.page_notes, document.extracted):
            if reading and reading.get(KEY):
                bare = {k: v for k, v in reading.items() if k != REUSED}
                await keep(session, reading[KEY], bare)


# --- the comparison with the checklist ------------------------------------------------------


def check_key(
    facts: str, requirements: list[Requirement], pages: list[NotedPage], files: list[Document]
) -> str:
    """The key of one comparison: every word the AI is given, the files whose pages it may be
    shown, the models and the code. Another bidder name or checklist value is another key."""
    s = get_settings()
    code = hashlib.sha256()
    for name in CHECKING_CODE:
        code.update(name.encode())
        code.update((_AI / name).read_bytes())
    everything = {
        "kind": "check",
        "facts": facts,
        "requirements": [(r.title, r.detail) for r in requirements],
        "pages": [(p.label, p.notes, p.readable, p.document) for p in pages],
        "files": [d.sha256 for d in files],
        "model": s.ai_model,
        "reasoning_effort": s.ai_reasoning_effort,
        "second_look": s.ai_model_hard if s.ai_second_look else None,
        "code": code.hexdigest(),
    }
    return hashlib.sha256(json.dumps(everything, sort_keys=True).encode()).hexdigest()


async def keep_check(
    session: AsyncSession,
    key: str,
    matching: Matching,
    requirements: list[Requirement],
    files: list[Document],
) -> None:
    """Keep a comparison without its ids: the same file and checklist get new ones. A page is
    kept as (file number, page), an answer at the place of its requirement."""
    number = {str(d.id): i for i, d in enumerate(files)}
    answers = []
    for requirement in requirements:
        answer = matching.answers[requirement.key]
        places = [[number[p["document_id"]], p["page"]] for p in answer["pages"]]
        answers.append({**answer, "pages": places})
    await keep(session, key, {"answers": answers, "models": matching.models})


async def reused_check(
    session: AsyncSession, key: str, requirements: list[Requirement], files: list[Document]
) -> Matching | None:
    """The answers of an earlier comparison with this key, or None."""
    saved = await _saved(session, key)
    if saved is None:
        return None
    matching = Matching(models=saved["models"])
    for requirement, answer in zip(requirements, saved["answers"], strict=True):
        places = [
            {
                "document_id": str(files[file].id),
                "filename": files[file].original_filename,
                "page": page,
            }
            for file, page in answer["pages"]
        ]
        matching.answers[requirement.key] = {**answer, "pages": places}
    return matching
