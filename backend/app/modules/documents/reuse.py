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
the same file is often uploaded again. The comparison of a bidder's files with the checklist is
kept there too (app/modules/evaluation/reuse.py).
"""

import hashlib
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Document, SavedReading
from app.pipelines.code_version import fingerprint

KEY = "reading"  # where the key is kept: extracted["reading"], page_notes["reading"]
REUSED = "reused_from"  # the document a copied reading came from
SAVED = "saved"  # ... or this, if that document was deleted

# The code that turns a file into a reading: prompts, schemas, page rendering, the AI call.
# The names are part of the key and stay when a file moves (app/pipelines/code_version.py).
READING_CODE = {
    "doc_types.py": "criteria/doc_types.py",
    "extract.py": "pipelines/extract.py",
    "find_parts.py": "pipelines/find_parts.py",
    "llm.py": "infrastructure/ai/llm.py",
    "nit_criteria.py": "pipelines/nit_criteria.py",
    "pages.py": "pipelines/pages.py",
    "tender_requirements.py": "pipelines/tender_requirements.py",
}
# Since the readings of 26 December 2026 were made, the files only moved, and an answer that
# Claude 5.6 could not fit to its shape is no longer used. No other answer is different.
SAME_AS = {
    "5a087a3aed6b0a5d6ad9c647f29c2f88decb487e4f6d414b9bdaef3cadc33720": (
        "74a03f12b29c9cd5fc2f145de188ccbaca3ad605428a93d8b55a2c09d96cb781"
    ),
}


def code_fingerprint() -> str:
    types = get_settings().domain_dir / "document_types.yaml"
    return fingerprint(READING_CODE, types, same_as=SAME_AS)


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
        saved = await saved_reading(session, key)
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
        saved = await saved_reading(session, key)
        return None if saved is None else {**saved, REUSED: SAVED}
    source, notes = row
    return None if notes is None else {**notes, REUSED: str(source)}


async def saved_reading(session: AsyncSession, key: str) -> dict[str, Any] | None:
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
