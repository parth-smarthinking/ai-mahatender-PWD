"""The tender itself and everything hanging off it: criteria, bids, documents.

    tenders ──< criteria
    tenders ──< bids >── companies
    tenders ──< documents >── bids (optional: NULL bid_id = the tender's own files, e.g. NIT)

Deleting a tender deletes its criteria, bids and documents (ON DELETE CASCADE).
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    BidStatus,
    CriterionMethod,
    DocumentStatus,
    TenderSource,
    TenderStatus,
    str_enum,
)

if TYPE_CHECKING:
    from app.models.organization import Company, Department

# Money: exact decimals (Numeric), never float. 16 digits, 2 after the point = up to
# Rs. 99,99,99,99,99,999.99, well above any tender.
Money = Numeric(16, 2)


class Tender(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tenders"

    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), index=True
    )
    reference_no: Mapped[str] = mapped_column(String(100), unique=True)  # e.g. "PWDE-2026-001"
    title: Mapped[str] = mapped_column(String(500))
    # Pilot = "pwd_electrical". Other departments are added by new values + criteria
    # templates, not by changing tables.
    work_category: Mapped[str] = mapped_column(String(60), index=True)
    status: Mapped[TenderStatus] = mapped_column(
        str_enum(TenderStatus, "tender_status"), default=TenderStatus.DRAFT
    )
    estimated_cost: Mapped[Decimal] = mapped_column(Money)
    emd_amount: Mapped[Decimal | None] = mapped_column(Money)
    bid_submission_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completion_months: Mapped[int | None] = mapped_column(Integer)
    # PWD region (domain/regions.yaml), for filtering; None = not set yet
    region: Mapped[str | None] = mapped_column(String(40), index=True)
    # Anything NIT-specific that we don't filter on yet. Promote to a column when we do.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Uploaded by an officer, or made by "Create tender" (then draft_id says which draft;
    # one draft = one tender). See app/modules/drafting/tender_link.py.
    source: Mapped[TenderSource] = mapped_column(
        str_enum(TenderSource, "tender_source"),
        default=TenderSource.UPLOADED,
        server_default=TenderSource.UPLOADED.value,
    )
    draft_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tender_drafts.id", ondelete="SET NULL"), unique=True
    )

    department: Mapped["Department"] = relationship(back_populates="tenders", lazy="raise")
    criteria: Mapped[list["Criterion"]] = relationship(
        back_populates="tender",
        lazy="raise",
        cascade="all, delete-orphan",
        passive_deletes=True,  # let the database's ON DELETE CASCADE do the work
        order_by="Criterion.sort_order",
    )
    bids: Mapped[list["Bid"]] = relationship(
        back_populates="tender", lazy="raise", cascade="all, delete-orphan", passive_deletes=True
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="tender", lazy="raise", cascade="all, delete-orphan", passive_deletes=True
    )


class TenderChecklist(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tender_checklists"
    __table_args__ = (
        UniqueConstraint("tender_id", "version"),
        Index(
            "uq_tender_checklists_active",
            "tender_id",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
        ),
    )

    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"))
    version: Mapped[int]
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    tender_values: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confirmed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Criterion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One eligibility criterion of a tender (C1..C8 in the PWD Electrical template)."""

    __tablename__ = "criteria"
    __table_args__ = (
        UniqueConstraint("checklist_id", "code"),
        Index(
            "uq_criteria_draft_code",
            "tender_id",
            "code",
            unique=True,
            postgresql_where=text("checklist_id IS NULL"),
        ),
    )

    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), index=True
    )
    checklist_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tender_checklists.id", ondelete="CASCADE")
    )
    code: Mapped[str] = mapped_column(String(20))  # "C1"
    title: Mapped[str] = mapped_column(String(500))
    # Which backend check evaluates it (app/criteria/checks.py), e.g. "average_turnover".
    # NULL = a custom criterion that the officer judges by hand.
    check: Mapped[str | None] = mapped_column(String(60))
    method: Mapped[CriterionMethod] = mapped_column(str_enum(CriterionMethod, "criterion_method"))
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # Document types that prove it, e.g. ["turnover_ca_certificate"]
    evidence_doc_types: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    rule_text: Mapped[str | None] = mapped_column(Text)  # the rule in words, for people
    source: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual")
    # When read from the NIT by AI: {page, quote, confidence, from_nit: [...], from_template: [...]}
    nit_evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    clause: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    mandatory: Mapped[bool] = mapped_column(default=True, server_default="true")
    needs_verification: Mapped[bool] = mapped_column(default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    tender: Mapped[Tender] = relationship(back_populates="criteria", lazy="raise")


class Bid(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bids"
    # A company bids at most once per tender.
    __table_args__ = (
        UniqueConstraint("tender_id", "company_id"),
        UniqueConstraint("tender_id", "official_bid_id"),
    )

    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[BidStatus] = mapped_column(
        str_enum(BidStatus, "bid_status"), default=BidStatus.SUBMITTED
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    official_bid_id: Mapped[str | None] = mapped_column(String(100))
    verification_dirty: Mapped[bool] = mapped_column(default=False, server_default="false")
    # The AI's comparison of the files with the checklist (app/modules/evaluation/bid_check.py).
    ai_check: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    quoted_amount: Mapped[Decimal | None] = mapped_column(Money)  # known after financial opening

    tender: Mapped[Tender] = relationship(back_populates="bids", lazy="raise")
    company: Mapped["Company"] = relationship(back_populates="bids", lazy="raise")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="bid", lazy="raise", cascade="all, delete-orphan", passive_deletes=True
    )


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An uploaded file. The bytes live in S3 storage; this row holds the facts about it."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("size_bytes >= 0", name="size_not_negative"),
        # A file belongs to a bid OR to a bidder's private pre-check, never both.
        CheckConstraint("bid_id IS NULL OR precheck_id IS NULL", name="bid_or_precheck"),
        CheckConstraint(
            "(part_of IS NULL AND page_from IS NULL AND page_to IS NULL) OR "
            "(part_of IS NOT NULL AND page_from >= 1 AND page_to >= page_from)",
            name="part_pages",
        ),
        # A part shares its file with the upload it belongs to; two uploads never share one.
        Index(
            "uq_documents_storage_key",
            "storage_key",
            unique=True,
            postgresql_where=text("part_of IS NULL"),
        ),
    )

    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), index=True
    )
    bid_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bids.id", ondelete="CASCADE"), index=True
    )
    # Set for files a bidder uploaded to their own pre-check: private to that bidder.
    precheck_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("prechecks.id", ondelete="CASCADE"), index=True
    )
    # One document inside an uploaded PDF that holds many (app/modules/documents/parts.py).
    part_of: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    page_from: Mapped[int | None]
    page_to: Mapped[int | None]
    # Matches a key in domain/document_types.yaml (e.g. "electrical_contractor_licence").
    # Plain text, not an enum: the list is configuration and grows per department.
    doc_type: Mapped[str | None] = mapped_column(String(80))
    original_filename: Mapped[str] = mapped_column(String(500))
    storage_key: Mapped[str] = mapped_column(String(1000))  # path in the bucket
    content_type: Mapped[str] = mapped_column(String(200))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # Proves the file wasn't changed later; indexed to find the same file read before.
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[DocumentStatus] = mapped_column(
        str_enum(DocumentStatus, "document_status"), default=DocumentStatus.UPLOADED
    )
    extracted: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    reviewed_facts: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    quality: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # What the AI noted on every page. Long, so it is loaded only when asked for.
    page_notes: Mapped[dict[str, Any] | None] = mapped_column(JSONB, deferred=True)

    tender: Mapped[Tender] = relationship(back_populates="documents", lazy="raise")
    bid: Mapped[Bid | None] = relationship(back_populates="documents", lazy="raise")
