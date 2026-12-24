"""Working with a tender draft: values in, questions out, documents made, approval.

Who decides what:
  * the officer's own entries always win; the AI never overwrites them (a different reading
    is shown to the officer as a conflict to settle)
  * the AI fills only fields the officer hasn't, and only with words it can quote
  * template defaults are the division's standard text, marked "template"
  * documents are made by code from the values exactly as shown; approval is a person's act
Every change is written to the audit log in the same transaction: that is the edit history.
"""

import asyncio
import io
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tender_intake import Intake
from app.models import Document, DraftStatus, TenderDraft, TenderDraftVersion, User
from app.services.audit import record_audit
from app.services.draft_tender import link_tender
from app.services.storage import DRAFT_FILES, Storage
from app.tender_docs.generate import CONTENT_TYPES, PREVIEW_WATERMARK, generate
from app.tender_docs.template import TenderTemplate
from app.tender_docs.values import check_values, tidy


def new_fields(template: TenderTemplate) -> dict[str, Any]:
    return {
        f.name: {"value": f.default, "source": "template"} for f in template.fields if f.default
    }


def plain_values(draft: TenderDraft) -> dict[str, Any]:
    return {name: entry.get("value") for name, entry in (draft.fields or {}).items()}


def _changed(draft: TenderDraft) -> None:
    draft.revision += 1
    # The documents no longer match the values. An approved version stays saved as it was;
    # it stays "the approved one" until a newer version is approved.
    draft.status = DraftStatus.EDITING


def apply_intake(
    session: AsyncSession, draft: TenderDraft, intake: Intake, text: str, actor: User
) -> list[dict[str, Any]]:
    """Merge the AI's reading. Returns conflicts with the officer's own entries."""
    fields = dict(draft.fields or {})
    conflicts: list[dict[str, Any]] = []
    filled: dict[str, Any] = {}
    for name, reading in intake.readings.items():
        current = fields.get(name) or {}
        if current.get("source") == "officer":
            if str(current.get("value")) != tidy(name, reading.value or ""):
                conflicts.append(
                    {
                        "field": name,
                        "yours": current.get("value"),
                        "text_says": reading.value,
                        "quote": reading.quote,
                    }
                )
            continue
        value = tidy(name, reading.value or "")
        fields[name] = {"value": value, "source": "ai", "quote": reading.quote,
                        "confidence": reading.confidence}  # fmt: skip
        filled[name] = value
    before = {k: (draft.fields or {}).get(k, {}).get("value") for k in filled}
    draft.fields = fields
    draft.input_text = text
    draft.ai_notes = {"unclear": intake.unclear, "conflicts": conflicts, "model": intake.model}
    _changed(draft)
    record_audit(
        session, action="tender_draft.ai_read", entity_type="tender_draft", entity_id=draft.id,
        actor=actor, before=before or None,
        after={"filled": filled, "unclear": intake.unclear, "conflicts": conflicts,
               "model": intake.model},
    )  # fmt: skip
    return conflicts


def set_fields(
    session: AsyncSession, draft: TenderDraft, changes: dict[str, Any], actor: User
) -> None:
    """The officer's own values (None clears a field). These are never overwritten by AI."""
    fields = dict(draft.fields or {})
    before, after = {}, {}
    for name, value in changes.items():
        old = (fields.get(name) or {}).get("value")
        new: Any
        if isinstance(value, list):  # an items table: rows kept as typed (checked later)
            new = [dict(row) for row in value] or None
        else:
            new = None if value is None or str(value).strip() == "" else tidy(name, str(value))
        if old == new and (fields.get(name) or {}).get("source") == "officer":
            continue  # same value, already the officer's: nothing changes
        before[name], after[name] = old, new
        if new is None:
            fields.pop(name, None)
        else:
            fields[name] = {"value": new, "source": "officer"}

    # Any field the officer answered settles the AI's open points on it, even when they
    # kept their own value ("13,250 is right, ignore what the text said").
    notes = dict(draft.ai_notes or {})
    settled = [c for c in notes.get("conflicts", []) if c["field"] in changes]
    notes["conflicts"] = [c for c in notes.get("conflicts", []) if c["field"] not in changes]
    notes["unclear"] = [u for u in notes.get("unclear", []) if u["field"] not in changes]
    if settled or notes != (draft.ai_notes or {}):
        draft.ai_notes = notes
    if after:
        draft.fields = fields
        _changed(draft)
    if after or settled:
        record_audit(
            session, action="tender_draft.fields_changed", entity_type="tender_draft",
            entity_id=draft.id, actor=actor, before=before or None,
            after={**after, **({"settled_conflicts": settled} if settled else {})},
        )  # fmt: skip


def questions(template: TenderTemplate, draft: TenderDraft) -> list[dict[str, str]]:
    """What the officer still has to answer, in form order."""
    values = plain_values(draft)
    errors, _ = check_values(template, values)
    notes = draft.ai_notes or {}
    unclear = {u["field"]: u["reason"] for u in notes.get("unclear", [])}
    conflicts = {c["field"] for c in notes.get("conflicts", [])}
    out = []
    for f in template.fields:
        if f.name in conflicts:
            kind, question = (
                "conflict",
                f"{f.label}: your text says something else. Which is right?",
            )
        elif errors.get(f.name) == "Missing":
            reason = unclear.get(f.name)
            kind = "unclear" if reason else "missing"
            question = f"Please give: {f.label}" + (f". Note: {reason}" if reason else "")
        elif f.name in errors:
            kind, question = "invalid", f"{f.label}: {errors[f.name]}"
        else:
            continue
        out.append({"field": f.name, "kind": kind, "question": question})
    return out


def _key(draft: TenderDraft, number: int, kind: str, doc: str, template: TenderTemplate) -> str:
    return f"{DRAFT_FILES}{draft.id}/v{number}/{kind}/{doc}.{template.documents[doc].format}"


async def _store(storage: Storage, key: str, data: bytes, content_type: str) -> None:
    await asyncio.to_thread(storage.put, key, io.BytesIO(data), content_type)


@dataclass
class AfterCommit:
    jobs: list[uuid.UUID] = field(default_factory=list)  # to enqueue once the rows are saved
    delete: list[str] = field(default_factory=list)  # stored files nobody uses any more


async def make_version(
    session: AsyncSession,
    storage: Storage,
    draft: TenderDraft,
    template: TenderTemplate,
    actor: User,
) -> tuple[TenderDraftVersion, AfterCommit]:
    """Generate the three documents (watermarked previews) from the draft's current values,
    and put them in the draft's tender in the Tenders section (created the first time).
    The caller has checked the values. FillError / XlsFillError name a field to fix.
    After committing, the caller does what AfterCommit lists (start jobs, delete old files)."""
    values = plain_values(draft)
    made = await asyncio.to_thread(generate, template, values, PREVIEW_WATERMARK)
    number = (
        await session.scalar(
            select(func.coalesce(func.max(TenderDraftVersion.number), 0)).where(
                TenderDraftVersion.draft_id == draft.id
            )
        )
        or 0
    ) + 1
    version = TenderDraftVersion(
        id=uuid.uuid4(), draft_id=draft.id, number=number, draft_revision=draft.revision,
        values=values, preview_files={}, inserted=made.inserted, checks=made.checks,
        created_by_id=actor.id, created_at=datetime.now(UTC),
    )  # fmt: skip
    keys = {}
    for doc, data in made.files.items():
        key = _key(draft, number, "preview", doc, template)
        await _store(storage, key, data, CONTENT_TYPES[template.documents[doc].format])
        keys[doc] = key
    version.preview_files = keys
    session.add(version)
    draft.status = DraftStatus.GENERATED
    record_audit(
        session, action="tender_draft.generated", entity_type="tender_draft", entity_id=draft.id,
        actor=actor, after={"version": number, "revision": draft.revision,
                            "checks_ok": made.ok, "values": values},
    )  # fmt: skip
    after = AfterCommit()
    if made.ok:  # documents that failed their checks may still carry old text: not a tender
        await session.flush()
        after.jobs = await link_tender(session, draft, version, template, made.files, keys,
                                       actor, final=False)  # fmt: skip
    after.delete = await _old_previews(session, draft, number)
    return version, after


async def _old_previews(session: AsyncSession, draft: TenderDraft, newest: int) -> list[str]:
    """Preview files of the older versions. Only the newest preview (and every final file) is
    kept; an old preview is made again from its saved values if someone opens it. A file a
    tender document still points to is kept."""
    keys = {
        key
        for v in await session.scalars(
            select(TenderDraftVersion).where(
                TenderDraftVersion.draft_id == draft.id, TenderDraftVersion.number < newest
            )
        )
        for key in (v.preview_files or {}).values()
    }
    if not keys:
        return []
    used = set(
        await session.scalars(select(Document.storage_key).where(Document.storage_key.in_(keys)))
    )
    return sorted(keys - used)


async def approve_version(
    session: AsyncSession,
    storage: Storage,
    draft: TenderDraft,
    version: TenderDraftVersion,
    template: TenderTemplate,
    actor: User,
) -> AfterCommit:
    """Make the final (unwatermarked) files from the version's own saved values and lock it.
    The draft's tender then uses the final files instead of the previews."""
    made = await asyncio.to_thread(generate, template, version.values, None)
    if not made.ok:
        failed = [c for c in made.checks if not c["ok"]]
        raise ValueError(f"Final documents failed their checks: {failed}")
    keys = {}
    for doc, data in made.files.items():
        key = _key(draft, version.number, "final", doc, template)
        await _store(storage, key, data, CONTENT_TYPES[template.documents[doc].format])
        keys[doc] = key
    now = datetime.now(UTC)
    version.final_files = keys
    version.approved_by_id = actor.id
    version.approved_at = now
    draft.approved_version_id = version.id
    draft.status = DraftStatus.APPROVED
    record_audit(
        session, action="tender_draft.approved", entity_type="tender_draft", entity_id=draft.id,
        actor=actor, after={"version": version.number, "values": version.values},
    )  # fmt: skip
    await session.flush()
    jobs = await link_tender(session, draft, version, template, made.files, keys, actor,
                             final=True)  # fmt: skip
    # The previews of this version are no longer used by the tender.
    used = set(
        await session.scalars(
            select(Document.storage_key).where(
                Document.storage_key.in_(list(version.preview_files.values()))
            )
        )
    )
    return AfterCommit(jobs=jobs, delete=sorted(set(version.preview_files.values()) - used))
