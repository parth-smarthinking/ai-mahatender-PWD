"""The standard text of a DTP, one clause per row, and the kinds of work each clause is for.

    clauses ──< clause_labels

A clause without a label is printed in every tender of its division and format; one with labels
only when a labelled kind of work was picked. Everything else about a division (offices, money
rules, form) stays in files: domain/tender_templates/<division>/.

There is no version table: every change is in the audit log with its text before and after, and
each generated version keeps the exact text it printed (tender_draft_versions.printed_clauses).
"""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Clause(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clauses"
    # Deferred: moving clauses to new places passes through states where two share one.
    __table_args__ = (
        UniqueConstraint(
            "division", "format", "section", "sort_order",
            name="uq_clauses_place", deferrable=True, initially="DEFERRED",
        ),
    )  # fmt: skip

    division: Mapped[str] = mapped_column(String(60), index=True)  # "south_mumbai"
    format: Mapped[str] = mapped_column(String(20), index=True)  # "A"
    section: Mapped[str] = mapped_column(String(60))  # a section key of format_<format>.yaml
    sort_order: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    # The body with {blanks}; its markup is described in drafting/documents/markup.py.
    text: Mapped[str] = mapped_column(Text)
    # Standard legal text: no blanks, and checked word for word in every document made.
    locked: Mapped[bool] = mapped_column(default=False, server_default="false")
    # True: printed only when ALL its labels are picked (e.g. a clause for EI together with fire).
    match_all: Mapped[bool] = mapped_column(default=False, server_default="false")
    active: Mapped[bool] = mapped_column(default=True, server_default="true")
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    labels: Mapped[list["ClauseLabel"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin",
        order_by="ClauseLabel.work_type",
    )  # fmt: skip

    @property
    def work_types(self) -> list[str]:
        return [label.work_type for label in self.labels]


class ClauseLabel(Base):
    __tablename__ = "clause_labels"

    clause_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clauses.id", ondelete="CASCADE"), primary_key=True
    )
    work_type: Mapped[str] = mapped_column(String(40), primary_key=True)  # "lift"
