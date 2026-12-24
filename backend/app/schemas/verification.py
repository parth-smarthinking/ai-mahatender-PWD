"""What an officer tells us about a bidder's document."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.criteria.verification import FACT_FIELDS, READ_AS
from app.schemas.text import PossibleYear

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Money = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2, allow_inf_nan=False)]

TECHNICAL_TYPES = {
    "tender_fee_receipt",
    "emd_receipt",
    "emd_exemption",
    "pan_aadhaar_link",
    "firm_constitution",
    "works_in_hand",
    "technical_personnel",
    "contractor_declaration",
    "tender_declaration",
    "self_attestation",
    "non_blacklisting",
    "document_affidavit",
    "site_visit_report",
    "technical_other",
}


class DocumentType(BaseModel):
    doc_type: str = Field(pattern=r"^[a-z][a-z0-9_]{2,79}$")


class ReviewedFacts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int | None = Field(default=None, ge=1)
    valid_upto: date | None = None
    registration_class: ShortText | None = None
    category: ShortText | None = None
    work_reference: ShortText | None = None
    name_of_work: ShortText | None = None
    completion_date: date | None = None
    completed_value_inr: Money | None = None
    qualifying_work: bool | None = None
    payment_confirmed: bool | None = None
    paid_at: Annotated[AwareDatetime, PossibleYear] | None = None
    paid_amount_inr: Money | None = None
    exemption_verified: bool | None = None
    gstin: ShortText | None = None
    pan: ShortText | None = None
    name: ShortText | None = None
    max_turnover_inr: Money | None = None
    total_commitments_inr: Money | None = None

    def fields_for(self, doc_type: str | None) -> dict[str, str | bool | datetime]:
        fields = self.model_dump(mode="json", exclude={"page"}, exclude_none=True)
        if fields.keys() - set(FACT_FIELDS.get(doc_type or "", ())):
            raise ValueError("These facts do not belong to this document type")
        return {READ_AS.get(name, name): value for name, value in fields.items()}
