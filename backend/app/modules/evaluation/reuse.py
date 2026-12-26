"""Use an earlier comparison of a bidder's files with the checklist again, instead of paying for
it twice: exactly the same words, pages, files, models and code (see documents/reuse.py)."""

import hashlib
import json

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import Document
from app.modules.documents.reuse import keep, saved_reading
from app.modules.evaluation.match import Matching, NotedPage, Requirement
from app.pipelines.code_version import fingerprint

# The code that compares the notes with the checklist (its answers depend on the notes too,
# and those are part of the key).
CHECKING_CODE = {
    "llm.py": "infrastructure/ai/llm.py",
    "match.py": "modules/evaluation/match.py",
    "pages.py": "pipelines/pages.py",
    "second_look.py": "modules/evaluation/second_look.py",
}
# Since the readings of 26 December 2026 were made, the files only moved, and an answer that
# Claude 5.6 could not fit to its shape is no longer used. No other answer is different.
SAME_AS = {
    "4baff116827c45b6a3f085b443eede309c14662b90b970b1f26d8347063f87ef": (
        "8045811185c79b670dba021df174bc30e8f0c560e06a71e0be27556517e4dea2"
    ),
}


def check_key(
    facts: str, requirements: list[Requirement], pages: list[NotedPage], files: list[Document]
) -> str:
    """The key of one comparison: every word the AI is given, the files whose pages it may be
    shown, the models and the code. Another bidder name or checklist value is another key."""
    s = get_settings()
    everything = {
        "kind": "check",
        "facts": facts,
        "requirements": [(r.title, r.detail) for r in requirements],
        "pages": [(p.label, p.notes, p.readable, p.document) for p in pages],
        "files": [d.sha256 for d in files],
        "model": s.ai_model,
        "reasoning_effort": s.ai_reasoning_effort,
        "second_look": s.ai_model_hard if s.ai_second_look else None,
        "code": fingerprint(CHECKING_CODE, same_as=SAME_AS),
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
    saved = await saved_reading(session, key)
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
