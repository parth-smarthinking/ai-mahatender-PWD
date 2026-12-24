"""All database models. Importing this package registers every table on `Base.metadata`,
which is what Alembic compares against the database."""

from app.models.base import Base
from app.models.enums import (
    BidStatus,
    CriterionMethod,
    DocumentStatus,
    DraftStatus,
    EmailStatus,
    JobStatus,
    ResultStatus,
    TenderSource,
    TenderStatus,
    UserRole,
)
from app.models.evaluation import CriterionResult
from app.models.organization import Company, Department, User
from app.models.page_words import PageWords
from app.models.precheck import Precheck
from app.models.shortfall import BidShortfall
from app.models.system import AuditLog, Job
from app.models.tender import Bid, Criterion, Document, Tender, TenderChecklist
from app.models.tender_draft import TenderDraft, TenderDraftVersion

__all__ = [
    "AuditLog",
    "Base",
    "Bid",
    "BidShortfall",
    "BidStatus",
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
    "ResultStatus",
    "Tender",
    "TenderChecklist",
    "TenderDraft",
    "TenderDraftVersion",
    "TenderSource",
    "TenderStatus",
    "User",
    "UserRole",
]
