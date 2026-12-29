"""Which clauses a tender prints, and each of them with its values.

A clause without labels is for every work. One with labels is printed when any of them was
picked, or, with match_all, when all of them were. Each clause is printed once.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Clause
from app.modules.drafting.documents.markup import PAGE_OF, PAGES, TABLES, blanks, fill
from app.modules.drafting.documents.template import Setup

SPECIFICATIONS = "specifications"  # its clauses are grouped by kind of work


class _Labelled(Protocol):
    @property
    def section(self) -> str: ...
    @property
    def sort_order(self) -> int: ...
    @property
    def match_all(self) -> bool: ...
    @property
    def work_types(self) -> list[str]: ...


@dataclass(frozen=True)
class Printed:
    """One clause as it goes into the documents. Saved with the version, so an approved text
    can always be made again, even when the clause was edited or deleted since."""

    clause_id: str
    section: str
    title: str
    text: str  # with its {blanks}
    locked: bool
    labels: tuple[str, ...] = ()

    def saved(self, tokens: Mapping[str, str]) -> dict[str, Any]:
        return {
            "clause_id": self.clause_id,
            "section": self.section,
            "title": self.title,
            "text": self.text,
            "locked": self.locked,
            "labels": list(self.labels),
            "text_as_printed": fill(self.text, tokens),
        }

    @classmethod
    def from_saved(cls, row: dict[str, Any]) -> "Printed":
        return cls(
            clause_id=row["clause_id"], section=row["section"], title=row["title"],
            text=row["text"], locked=row["locked"], labels=tuple(row["labels"]),
        )  # fmt: skip


def is_printed(clause: _Labelled, picked: set[str]) -> bool:
    labels = set(clause.work_types)
    if not labels:
        return True
    return labels <= picked if clause.match_all else bool(labels & picked)


def pick[C: _Labelled](clauses: Iterable[C], setup: Setup) -> list[C]:
    """The clauses for this setup, in the order they are printed."""
    sections = {s.key: i for i, s in enumerate(setup.format.sections)}
    order = [w.key for w in setup.work_types]
    picked = setup.labels

    def place(clause: C) -> tuple[int, int, int]:
        group = 0
        if clause.section == SPECIFICATIONS and clause.work_types:
            # under the first picked work it belongs to; "manpower" pages come last
            group = 1 + min(
                (order.index(k) for k in clause.work_types if k in order), default=len(order)
            )
        return sections[clause.section], group, clause.sort_order

    chosen = [c for c in clauses if c.section in sections and is_printed(c, picked)]
    return sorted(chosen, key=place)


async def clauses_for(session: AsyncSession, setup: Setup) -> list[Printed]:
    rows = await session.scalars(
        select(Clause).where(
            Clause.division == setup.division.id,
            Clause.format == setup.format.key,
            Clause.active,
        )
    )
    return [
        Printed(str(c.id), c.section, c.title, c.text, c.locked, tuple(c.work_types))
        for c in pick(rows, setup)
    ]


def values_used(clauses: Iterable[Printed]) -> list[str]:
    """The blanks these clauses fill from the draft's values (not page numbers or tables)."""
    names = dict.fromkeys(name for c in clauses for name in blanks(c.text))
    return [n for n in names if n not in (*TABLES, PAGES) and not n.startswith(PAGE_OF)]
