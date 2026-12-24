"""Fixed lists of allowed values (statuses and roles).

Stored as plain text with a CHECK constraint, not as a PostgreSQL ENUM type: adding a value
later is then an ordinary migration. `str_enum()` builds that column type.
"""

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


def str_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,  # VARCHAR, not CREATE TYPE
        create_constraint=True,  # ...plus CHECK (status IN (...))
        length=40,
        values_callable=lambda e: [m.value for m in e],  # store "submitted", not "SUBMITTED"
        validate_strings=True,
    )


class SignatureStatus(StrEnum):
    REVIEW = "review"  # an officer has to look
    APPROVED = "approved"  # by an officer
    MATCHED = "matched"  # almost the same picture as an approved one
    REJECTED = "rejected"  # an officer says it is wrong
    NOT_SIGNATURE = "not_signature"  # a stamp or printed words found by mistake


class SignerSide(StrEnum):
    BIDDER = "bidder"
    DEPARTMENT = "department"  # an officer of the PWD or of another government office
    OTHER = "other"  # chartered accountant, notary, witness, bank


class UserRole(StrEnum):
    ADMIN = "admin"
    TENDER_OFFICER = "tender_officer"  # creates tenders, decides
    EVALUATOR = "evaluator"  # reviews bids, sees AI suggestions
    BIDDER = "bidder"  # contractor using pre-check / eligibility tools


class TenderSource(StrEnum):
    UPLOADED = "uploaded"  # created by an officer, its papers uploaded
    GENERATED = "generated"  # made by "Create tender" (tender_drafts); one draft = one tender


class TenderStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    BID_CLOSED = "bid_closed"
    UNDER_EVALUATION = "under_evaluation"
    EVALUATED = "evaluated"
    AWARDED = "awarded"
    CANCELLED = "cancelled"


class CriterionMethod(StrEnum):
    RULE = "rule"  # code decides (dates, amounts)
    LLM = "llm"  # AI reads and judges
    LLM_RULE = "llm+rule"  # AI extracts values, code decides
    MANUAL = "manual"  # custom criterion: the officer judges it by hand


class BidStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_EVALUATION = "under_evaluation"
    CLARIFICATION_REQUESTED = "clarification_requested"
    SHORTFALL = "shortfall"  # documents asked for by email, waiting for them
    QUALIFIED = "qualified"
    DISQUALIFIED = "disqualified"
    WITHDRAWN = "withdrawn"


class EmailStatus(StrEnum):
    """A shortfall email: waiting for the worker, delivered to the mail server, or refused.
    BY_HAND: no email; the officer gives the bidder the downloaded letter."""

    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"
    BY_HAND = "by_hand"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ResultStatus(StrEnum):
    """Outcome of one criterion for one bid."""

    MET = "MET"
    NOT_MET = "NOT_MET"
    UNCLEAR = "UNCLEAR"  # a fact is missing or unreadable: the officer must look
    NOT_APPLICABLE = "NOT_APPLICABLE"


class DraftStatus(StrEnum):
    """A tender being prepared with "Create tender with AI"."""

    EDITING = "editing"  # values still being given or corrected
    GENERATED = "generated"  # documents made from the current values, waiting for approval
    APPROVED = "approved"  # the officer approved a version; its files are final
