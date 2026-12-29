"""The standard text of the DTPs: listing it, changing it, and seeing what a tender would print.

A saved change is live at once for every document made afterwards, so only admins may make one,
and each is in the audit log with the text before and after. Documents made earlier keep the
text they were made with.
"""

import uuid
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Conflict, Invalid, NotFound
from app.models import AuditLog, Clause, ClauseLabel, User
from app.modules.clauses.rules import clause_problems, format_of
from app.modules.clauses.schemas import (
    ClauseCreate,
    ClauseHistoryItem,
    ClauseRead,
    ClauseUpdate,
    PreviewRequest,
)
from app.modules.drafting.documents.assemble import pick
from app.modules.drafting.documents.division import DtpFormat, load_division
from app.modules.drafting.documents.markup import blanks
from app.modules.drafting.documents.template import compose
from app.services.audit import record_audit

GAP = 10  # between the places of two clauses, so that one can be put between them


def to_read(clause: Clause) -> ClauseRead:
    return ClauseRead(
        **{k: getattr(clause, k) for k in ("id", "division", "format", "updated_at")},
        **snapshot(clause),
        blanks=list(dict.fromkeys(blanks(clause.text))),
    )


def snapshot(clause: Clause) -> dict[str, Any]:
    fields = ("section", "sort_order", "title", "text", "locked", "match_all", "active")
    return {**{f: getattr(clause, f) for f in fields}, "labels": sorted(clause.work_types)}


def _format(division: str, fmt: str) -> DtpFormat:
    found = format_of(division, fmt)
    if found is None:
        raise NotFound("Unknown division or format")
    return found


def _check(division: str, fmt: str, wanted: dict[str, Any]) -> None:
    """Refuse a clause that could not be printed. `wanted`: as from `snapshot`."""
    names = ("section", "text", "locked", "match_all", "labels")
    found = clause_problems(division, _format(division, fmt), **{n: wanted[n] for n in names})
    if found:
        raise Invalid("; ".join(found))


async def _clause(session: AsyncSession, clause_id: uuid.UUID) -> Clause:
    clause = await session.get(Clause, clause_id)
    if clause is None:
        raise NotFound("Clause not found")
    return clause


async def _commit(session: AsyncSession) -> None:
    try:
        await session.flush()
        await session.execute(text("SET CONSTRAINTS uq_clauses_place IMMEDIATE"))
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if "uq_clauses_place" not in str(exc):
            raise
        raise Conflict("Another clause already has this place in the section") from exc


async def list_clauses(
    session: AsyncSession, division: str, fmt: str, section: str | None, work_type: str | None
) -> list[ClauseRead]:
    order = [s.key for s in _format(division, fmt).sections]
    query = select(Clause).where(Clause.division == division, Clause.format == fmt)
    if section:
        query = query.where(Clause.section == section)
    if work_type:
        query = query.where(Clause.labels.any(ClauseLabel.work_type == work_type))
    rows = list(await session.scalars(query))
    # A section the format no longer has comes last, so its clauses are not forgotten.
    rows.sort(
        key=lambda c: (order.index(c.section) if c.section in order else len(order), c.sort_order)
    )
    return [to_read(c) for c in rows]


async def create_clause(body: ClauseCreate, session: AsyncSession, user: User) -> ClauseRead:
    place = body.sort_order
    if place is None:
        last = await session.scalar(
            select(func.max(Clause.sort_order)).where(
                Clause.division == body.division,
                Clause.format == body.format,
                Clause.section == body.section,
            )
        )
        place = (last or 0) + GAP
    clause = Clause(
        id=uuid.uuid4(), **body.model_dump(exclude={"labels", "sort_order"}), sort_order=place,
        updated_by_id=user.id,
    )  # fmt: skip
    _check(body.division, body.format, body.model_dump())
    clause.labels = [ClauseLabel(work_type=key) for key in sorted(body.labels)]
    session.add(clause)
    record_audit(
        session, action="clause.created", entity_type="clause", entity_id=clause.id, actor=user,
        after={"division": clause.division, "format": clause.format, **snapshot(clause)},
    )  # fmt: skip
    await _commit(session)
    await session.refresh(clause)
    return to_read(clause)


async def update_clause(
    clause_id: uuid.UUID, body: ClauseUpdate, session: AsyncSession, user: User
) -> ClauseRead:
    clause = await _clause(session, clause_id)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    labels = changes.pop("labels", None)
    apply_changes(session, clause, changes, labels, user)
    await _commit(session)
    await session.refresh(clause)
    return to_read(clause)


def apply_changes(
    session: AsyncSession, clause: Clause, changes: dict[str, Any], labels: list[str] | None,
    actor: User | None,
) -> bool:  # fmt: skip
    """Change a clause, check the result and write the audit entries. False: nothing changed."""
    before = snapshot(clause)
    wanted = {**before, **changes, **({} if labels is None else {"labels": labels})}
    _check(clause.division, clause.format, wanted)
    for key, value in changes.items():
        setattr(clause, key, value)
    if labels is not None and sorted(labels) != before["labels"]:
        keep = [label for label in clause.labels if label.work_type in labels]
        new = sorted(set(labels) - {label.work_type for label in keep})
        clause.labels = [*keep, *(ClauseLabel(work_type=key) for key in new)]
    after = snapshot(clause)
    changed = {k for k in after if after[k] != before[k]}
    if not changed:
        return False
    clause.updated_by_id = actor.id if actor else None
    for action, keys in (
        ("clause.labels_changed", changed & {"labels", "match_all"}),
        ("clause.updated", changed - {"labels", "match_all"}),
    ):
        if keys:
            record_audit(
                session, action=action, entity_type="clause", entity_id=clause.id, actor=actor,
                before={k: before[k] for k in sorted(keys)},
                after={k: after[k] for k in sorted(keys)},
            )  # fmt: skip
    return True


async def history(clause_id: uuid.UUID, session: AsyncSession) -> list[ClauseHistoryItem]:
    clause = await _clause(session, clause_id)
    rows = await session.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.entity_type == "clause", AuditLog.entity_id == clause.id)
        .order_by(AuditLog.created_at.desc())
    )
    return [
        ClauseHistoryItem(
            at=a.created_at, by=email, action=a.action, before=a.before, after=a.after
        )
        for a, email in rows
    ]


async def preview(body: PreviewRequest, session: AsyncSession) -> list[ClauseRead]:
    """The clauses a tender with these kinds of work would print, in order."""
    _format(body.division, body.format)
    division = load_division(body.division)
    offices = [o.key for o in division.offices if o.format == body.format] if division else []
    # Which office it is does not change the clauses, only the values in them.
    template = compose(body.division, body.format, offices[0], body.work_types) if offices else None
    if template is None or template.setup is None:
        raise Invalid("Unknown kind of work, or one given twice")
    rows = await session.scalars(
        select(Clause).where(
            Clause.division == body.division, Clause.format == body.format, Clause.active
        )
    )
    return [to_read(c) for c in pick(rows, template.setup)]
