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
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Document

KEY = "reading"  # where the key is kept: extracted["reading"], page_notes["reading"]
REUSED = "reused_from"  # the document a copied reading came from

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
        return None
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
        return None
    source, notes = row
    return None if notes is None else {**notes, REUSED: str(source)}
