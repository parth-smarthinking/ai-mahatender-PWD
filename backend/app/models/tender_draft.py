"""A tender being prepared with "Create tender with AI", and each set of documents made.

    tender_drafts ──< tender_draft_versions

A draft holds the officer's values, each with where it came from ("officer", "ai" with the
words it was read from, or "template" for the division's standard text, or
"rule" for a value code worked out from the others). Every "Generate"
makes a new numbered version: earlier ones stay, so the officer can compare and the approved
one is kept exactly as approved. Who changed what and when is in the audit log.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import DraftStatus, str_enum


class TenderDraft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tender_drafts"

    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # An old format, "south_mumbai_b1_v1" (one PDF filled in; fixed for the life of the draft),
    # or "<division>/<format>", "south_mumbai/A": built from clauses for the setup below.
    template_key: Mapped[str] = mapped_column(String(80))
    division: Mapped[str | None] = mapped_column(String(60))
    dtp_format: Mapped[str | None] = mapped_column(String(20))
    office: Mapped[str | None] = mapped_column(String(60))
    # in the order the officer picked them, e.g. ["ei", "cctv"]: also the order of the sub-works
    work_types: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    status: Mapped[DraftStatus] = mapped_column(
        str_enum(DraftStatus, "draft_status"), default=DraftStatus.EDITING
    )
    # What the officer typed or said (the edited transcript), latest first-hand input.
    input_text: Mapped[str | None] = mapped_column(Text)
    # {field: {"value": ..., "source": "officer"|"ai"|"template"|"rule", "quote": ...,
    #          "confidence": ..., "rule": "1% of ..."}}
    fields: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Last AI reading: what it couldn't settle, e.g. [{"field": "emd", "reason": "..."}]
    ai_notes: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # +1 on every change to the values; a version remembers the revision it was made from,
    # so an approval of documents older than the values is refused.
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    approved_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tender_draft_versions.id", ondelete="SET NULL", use_alter=True)
    )


class TenderDraftVersion(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "tender_draft_versions"
    __table_args__ = (UniqueConstraint("draft_id", "number"),)

    draft_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tender_drafts.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)  # 1, 2, 3... per draft
    draft_revision: Mapped[int] = mapped_column(Integer)
    values: Mapped[dict[str, Any]] = mapped_column(JSONB)  # exactly what was printed
    # {"dtp": storage key, ...}: watermarked previews; the BOQ (can't be watermarked) is only
    # handed out after approval
    preview_files: Mapped[dict[str, str]] = mapped_column(JSONB)
    final_files: Mapped[dict[str, str] | None] = mapped_column(JSONB)  # set on approval
    inserted: Mapped[dict[str, Any]] = mapped_column(JSONB)  # where each value was written
    checks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    # "stamp": values written on an old tender's PDF; "word": built from clauses
    engine: Mapped[str] = mapped_column(String(20), default="stamp", server_default="stamp")
    # The Word files an officer may change before the PDF is made: {"dtp": storage key, "notice":
    # ..., "dtp_made": as it was generated, "notice_made": ...}. None: made without that step
    word_files: Mapped[dict[str, str] | None] = mapped_column(JSONB)
    word_revision: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # +1 a save
    word_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pdf_revision: Mapped[int | None] = mapped_column(Integer)  # the word_revision of its PDFs
    # What the officer changed: [{document, before, after, locked, values}]; set with the PDFs
    word_changes: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # Every clause as it was printed: the approved text can't change when a clause is edited
    printed_clauses: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
