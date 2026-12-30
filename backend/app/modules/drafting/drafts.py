"""Working with a tender draft: values in, questions out, documents made, approval.

Who decides what:
  * the officer's own entries always win; the AI never overwrites them (a different reading
    is shown to the officer as a conflict to settle)
  * the AI fills only fields the officer hasn't, and only with words it can quote
  * template defaults are the division's standard text, marked "template"
  * a draft with a setup (division, office, kinds of work) also has values worked out by a rule,
    marked "rule": they follow the other values until the officer enters their own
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

from app.infrastructure.storage.s3 import DRAFT_FILES, Storage
from app.models import Document, DraftStatus, TenderDraft, TenderDraftVersion, User
from app.modules.drafting.documents.assemble import Printed, clauses_for
from app.modules.drafting.documents.checks import result
from app.modules.drafting.documents.edited import read_edited
from app.modules.drafting.documents.generate import CONTENT_TYPES, PREVIEW_WATERMARK, produce
from app.modules.drafting.documents.pdf_export import to_pdf
from app.modules.drafting.documents.rules import calculate
from app.modules.drafting.documents.template import (
    CALCULATED,
    TenderTemplate,
    compose,
    load_tender_template,
)
from app.modules.drafting.documents.values import check_values, tidy
from app.modules.drafting.intake import Intake
from app.modules.drafting.tender_link import link_tender
from app.services.audit import record_audit

WORD_DOCS = ("dtp", "notice")  # what an officer may change in the Word editor


def template_of(draft: TenderDraft) -> TenderTemplate | None:
    """Its form and documents: composed from its setup, or the old format it was begun with."""
    if draft.division:
        return compose(
            draft.division, draft.dtp_format or "", draft.office or "", draft.work_types or []
        )
    return load_tender_template(draft.template_key)


def new_fields(template: TenderTemplate) -> dict[str, Any]:
    out: dict[str, Any] = {
        f.name: {"value": f.default, "source": "template"} for f in template.fields if f.default
    }
    if template.setup:
        rows = [
            {**r.model_dump(include={"code", "title", "check", "documents", "params"}),
             "custom": False}
            for r in template.setup.requirements()
        ]  # fmt: skip
        if rows:
            out["requirements"] = {"value": rows, "source": "template"}
        presets = {w.key: w.item_presets for w in template.setup.work_types if w.item_presets}
        if presets:
            out["items"] = {"value": presets, "source": "template"}
        out = with_rules(out, template)
    return out


def with_rules(fields: dict[str, Any], template: TenderTemplate) -> dict[str, Any]:
    """The fields with the values the division's rules give now. What the officer entered, or
    said to the AI, stays; a value whose rule no longer gives one (no items yet) goes."""
    if template.setup is None:
        return fields
    given = {
        n: e.get("value") for n, e in fields.items()
        if not (n in CALCULATED and e["source"] == "rule")
    }  # fmt: skip
    ruled = calculate(given, template.setup)
    out = {n: e for n, e in fields.items() if not (n in CALCULATED and e["source"] == "rule")}
    for name, found in ruled.items():
        if name not in out:
            out[name] = {"value": found.value, "source": "rule", "rule": found.rule}
    return out


def change_setup(
    session: AsyncSession, draft: TenderDraft, old: TenderTemplate, new: TenderTemplate,
    actor: User,
) -> list[str]:  # fmt: skip
    """Move a draft to another office or other kinds of work. Values are kept by field name;
    returns the names of what no longer has a place ("items.cctv": the items of that work)."""
    assert new.setup is not None and old.setup is not None
    fields = dict(draft.fields or {})
    names = {f.name for f in new.fields}
    dropped = {n: fields.pop(n)["value"] for n in sorted(set(fields) - names)}
    kinds = [w.key for w in new.setup.work_types]
    items = fields.get("items")
    if items:
        with_items = {w.key for w in new.setup.sub_works}
        for key in [k for k in items["value"] if k not in with_items]:
            dropped[f"items.{key}"] = items["value"][key]
        kept = {k: v for k, v in items["value"].items() if k in with_items}
        fields["items"] = {**items, "value": kept}
        if not kept:
            fields.pop("items")
    defaults = new_fields(new)
    papers, standard = fields.get("requirements"), defaults.get("requirements")
    if papers and standard:
        if papers["source"] == "officer":  # their list stays; only new codes are added
            codes = {row.get("code") for row in papers["value"]}
            extra = [row for row in standard["value"] if row["code"] not in codes]
            fields["requirements"] = {**papers, "value": [*papers["value"], *extra]}
        else:
            fields["requirements"] = standard
    before = {"office": draft.office, "work_types": draft.work_types, "dropped": dropped}
    # The division's own text follows the new setup; what someone entered stays.
    entered = {n: e for n, e in fields.items() if e["source"] != "template" or n not in defaults}
    draft.fields = with_rules({**defaults, **entered}, new)
    draft.office, draft.work_types = new.setup.office.key, kinds
    draft.dtp_format, draft.template_key = new.setup.format.key, new.key
    _changed(draft)
    record_audit(
        session, action="tender_draft.setup_changed", entity_type="tender_draft",
        entity_id=draft.id, actor=actor, before=before,
        after={"office": draft.office, "work_types": kinds, "template": new.key},
    )  # fmt: skip
    return list(dropped)


def plain_values(draft: TenderDraft) -> dict[str, Any]:
    return {name: entry.get("value") for name, entry in (draft.fields or {}).items()}


def _changed(draft: TenderDraft) -> None:
    draft.revision += 1
    # The documents no longer match the values. An approved version stays saved as it was;
    # it stays "the approved one" until a newer version is approved.
    draft.status = DraftStatus.EDITING


def apply_intake(
    session: AsyncSession, draft: TenderDraft, intake: Intake, text: str, actor: User,
    template: TenderTemplate,
) -> list[dict[str, Any]]:  # fmt: skip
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
    draft.fields = with_rules(fields, template)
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
    session: AsyncSession, draft: TenderDraft, changes: dict[str, Any], actor: User,
    template: TenderTemplate,
) -> None:  # fmt: skip
    """The officer's own values (None clears a field). These are never overwritten by AI.
    Items by kind of work may be sent for some of the kinds: the others stay as they are."""
    fields = dict(draft.fields or {})
    before, after = {}, {}
    for name, value in changes.items():
        old = (fields.get(name) or {}).get("value")
        new: Any
        if isinstance(value, list):  # an items table: rows kept as typed (checked later)
            new = [dict(row) for row in value] or None
        elif isinstance(value, dict):  # {kind of work: rows}
            parts = {**(old if isinstance(old, dict) else {}), **value}
            new = {k: [dict(row) for row in rows] for k, rows in parts.items() if rows} or None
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
        draft.fields = with_rules(fields, template)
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
    word_first: bool = False,
) -> tuple[TenderDraftVersion, AfterCommit]:
    """Generate the three documents (watermarked previews) from the draft's current values,
    and put them in the draft's tender in the Tenders section (created the first time).
    The caller has checked the values. FillError / XlsFillError name a field to fix.
    After committing, the caller does what AfterCommit lists (start jobs, delete old files).

    `word_first`: the DTP and the notice stop at their Word files, which the officer may change;
    `make_pdfs` goes on from there."""
    values = plain_values(draft)
    clauses = await clauses_for(session, template.setup) if template.setup else None
    mark = None if word_first else PREVIEW_WATERMARK
    made = await asyncio.to_thread(produce, template, values, mark, clauses)
    if template.setup and not await _made_before(session, draft):
        made.checks.append(
            result("all", "unused_combination", True,
                   "These kinds of work were not used together before in this division: read the "
                   "documents with extra care.", level="warning")
        )  # fmt: skip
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
        created_by_id=actor.id, created_at=datetime.now(UTC), engine=template.engine,
        printed_clauses=made.printed,
    )  # fmt: skip
    keys = {}
    if word_first:
        version.word_files, version.word_revision = {}, 1
        version.word_saved_at = version.created_at
        for doc in WORD_DOCS:
            data = made.files[f"{doc}_docx"]
            for name, kind in ((doc, "word"), (f"{doc}_made", "made")):
                key = _key(draft, number, kind, f"{doc}_docx", template)
                await _store(storage, key, data, CONTENT_TYPES["docx"])
                version.word_files[name] = key
        made.files = {"boq": made.files["boq"]}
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
    # Documents that failed their checks may still carry old text: not a tender
    if made.ok and not word_first:
        await session.flush()
        after.jobs = await link_tender(session, draft, version, template, made.files, keys,
                                       actor, final=False)  # fmt: skip
    after.delete = await _old_previews(session, draft, number)
    return version, after


async def save_word(
    session: AsyncSession, storage: Storage, draft: TenderDraft, version: TenderDraftVersion,
    doc: str, data: bytes, actor: User,
) -> str:  # fmt: skip
    """The officer saved a Word file in the editor. Returns the file it replaces, to delete.
    One entry in the history for each round of editing, not for every save."""
    assert version.word_files is not None
    if version.pdf_revision == version.word_revision or version.word_revision == 1:
        record_audit(
            session, action="tender_draft.word_edited", entity_type="tender_draft",
            entity_id=draft.id, actor=actor, after={"version": version.number, "document": doc},
        )  # fmt: skip
    version.word_revision += 1
    version.word_saved_at = datetime.now(UTC)
    old = version.word_files[doc]
    # A name of its own for every save: the old file stays until the row points to the new one
    key = f"{DRAFT_FILES}{draft.id}/v{version.number}/word/{doc}_r{version.word_revision}.docx"
    await _store(storage, key, data, CONTENT_TYPES["docx"])
    version.word_files = {**version.word_files, doc: key}
    return old


async def make_pdfs(
    session: AsyncSession, storage: Storage, draft: TenderDraft, version: TenderDraftVersion,
    template: TenderTemplate, actor: User,
) -> AfterCommit:  # fmt: skip
    """The previews from the Word files as they are now, what the officer changed in them, and
    the draft's tender in the Tenders section."""
    assert version.word_files is not None
    clauses = saved_clauses(version) or []
    found: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    files: dict[str, bytes] = {}
    for doc in WORD_DOCS:
        made = await asyncio.to_thread(storage.read, version.word_files[f"{doc}_made"])
        now = await asyncio.to_thread(storage.read, version.word_files[doc])
        done = await asyncio.to_thread(
            read_edited, template, version.values, clauses, doc, made, now, PREVIEW_WATERMARK
        )
        files[doc] = done.pdf
        found += done.changes
        checks += done.checks
    gone = {f"{name}_consistent" for change in found for name in change["values"]}
    for check in version.checks:
        if check["document"] in WORD_DOCS:
            continue  # counted again above
        if check["check"].endswith("_consistent"):
            differs = check["check"] in gone
            said = "The Word file was changed: it is no longer as in the form"
            check = {**check, "level": "warning" if differs else "error",
                     "detail": said if differs else None}  # fmt: skip
        checks.append(check)
    keys = dict(version.preview_files)
    for doc, data in files.items():
        keys[doc] = _key(draft, version.number, "preview", doc, template)
        await _store(storage, keys[doc], data, CONTENT_TYPES["pdf"])
    version.preview_files, version.pdf_revision = keys, version.word_revision
    version.word_changes, version.checks = found, checks
    record_audit(
        session, action="tender_draft.pdf_made", entity_type="tender_draft", entity_id=draft.id,
        actor=actor, after={"version": version.number, "changes": found},
    )  # fmt: skip
    after = AfterCommit()
    if all(c["ok"] for c in checks):
        await session.flush()
        after.jobs = await link_tender(session, draft, version, template, files, keys, actor,
                                       final=False)  # fmt: skip
    return after


async def _final_files(
    storage: Storage, version: TenderDraftVersion, template: TenderTemplate
) -> dict[str, bytes]:
    """The files to approve: made again from the saved values, or from the edited Word files."""
    if version.word_files is not None:
        out = {}
        for doc in WORD_DOCS:
            word = await asyncio.to_thread(storage.read, version.word_files[doc])
            out[doc], out[f"{doc}_docx"] = await asyncio.to_thread(to_pdf, word), word
        out["boq"] = await asyncio.to_thread(storage.read, version.preview_files["boq"])
        return out
    made = await asyncio.to_thread(produce, template, version.values, None, saved_clauses(version))
    if not made.ok:
        failed = [c for c in made.checks if not c["ok"]]
        raise ValueError(f"Final documents failed their checks: {failed}")
    if made.printed != version.printed_clauses:  # the office's own details or page numbers
        raise ValueError(
            "The division's details changed since the preview: generate the documents again"
        )
    return made.files


async def _made_before(session: AsyncSession, draft: TenderDraft) -> bool:
    """Were documents ever made for the same kinds of work, in any order, in this division?"""
    rows = await session.scalars(
        select(TenderDraft.work_types)
        .join(TenderDraftVersion, TenderDraftVersion.draft_id == TenderDraft.id)
        .where(TenderDraft.division == draft.division)
    )
    return any(set(kinds) == set(draft.work_types) for kinds in rows)


def saved_clauses(version: TenderDraftVersion) -> list[Printed] | None:
    """The clauses a version was made from, as they were then."""
    if version.printed_clauses is None:
        return None
    return [Printed.from_saved(row) for row in version.printed_clauses]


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
    """Make the final (unwatermarked) files of the version and lock it.
    The draft's tender then uses the final files instead of the previews."""
    files = await _final_files(storage, version, template)
    keys = {}
    for doc, data in files.items():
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
        actor=actor, after={"version": version.number, "values": version.values,
                            "word_changes": len(version.word_changes or [])},
    )  # fmt: skip
    await session.flush()
    jobs = await link_tender(session, draft, version, template, files, keys, actor,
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
