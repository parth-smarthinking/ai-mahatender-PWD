"""All database models. Importing this package registers every table on `Base.metadata`,
which is what Alembic compares against the database."""

from app.models.base import Base
from app.models.clause import Clause, ClauseLabel
from app.models.enums import (
    BidStatus,
    CriterionMethod,
    DocumentStatus,
    DraftStatus,
    EmailStatus,
    JobStatus,
    ResultStatus,
    SignatureStatus,
    SignerSide,
    TenderSource,
    TenderStatus,
    UserRole,
)
from app.models.evaluation import CriterionResult
from app.models.organization import Company, Department, User
from app.models.page_words import PageWords
from app.models.precheck import Precheck
from app.models.refresh_token import RefreshToken
from app.models.saved_reading import SavedReading
from app.models.shortfall import BidShortfall
from app.models.signature import BidSignature
from app.models.system import AuditLog, Job
from app.models.tender import Bid, Criterion, Document, Tender, TenderChecklist
from app.models.tender_draft import TenderDraft, TenderDraftVersion

__all__ = [
    "AuditLog",
    "Base",
    "Bid",
    "BidShortfall",
    "BidSignature",
    "BidStatus",
    "Clause",
    "ClauseLabel",
    "Company",
    "Criterion",
    "CriterionMethod",
    "CriterionResult",
    "Department",
    "Document",
    "DocumentStatus",
    "DraftStatus",
    "EmailStatus",
    "Job",
    "JobStatus",
    "PageWords",
    "Precheck",
    "RefreshToken",
    "ResultStatus",
    "SavedReading",
    "SignatureStatus",
    "SignerSide",
    "Tender",
    "TenderChecklist",
    "TenderDraft",
    "TenderDraftVersion",
    "TenderSource",
    "TenderStatus",
    "User",
    "UserRole",
]
