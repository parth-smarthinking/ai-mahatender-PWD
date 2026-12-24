"""The four major checks an officer sees. Every requirement belongs to exactly one."""

import re
from typing import Any

LEGAL, WORK, FINANCE, RESOURCES = "legal", "work", "finance", "resources"
AREAS = (LEGAL, WORK, FINANCE, RESOURCES)

_BY_CHECK = {
    "licence_valid": LEGAL,
    "pwd_registration": LEGAL,
    "gst_registration": LEGAL,
    "pan": LEGAL,
    "verified_experience": WORK,
    "similar_works": WORK,
    "average_turnover": FINANCE,
    "maximum_turnover": FINANCE,
    "bid_capacity": FINANCE,
    "tender_fee": FINANCE,
    "earnest_money": FINANCE,
    "supervisor_certificate": RESOURCES,
}
_BY_DOCUMENT = {
    "works_in_hand": WORK,
    "site_visit_report": WORK,
    "technical_personnel": RESOURCES,
    "supervisor_competency_certificate": RESOURCES,
    "bid_capacity_statement": FINANCE,
    "turnover_ca_certificate": FINANCE,
    "work_completion_certificate": WORK,
}
# Only for requirements with neither; the first that fits wins.
_WORDS = (
    (
        FINANCE,
        r"turnover|balance sheet|profit|income tax|solvency|net ?worth|bid capacity|commitments",
    ),
    (LEGAL, r"declar|undertaking|affidavit for|black.?list|integrity|self.?attest|power of att"),
    (RESOURCES, r"machiner|equipment|\btools?\b|apprentice|technical (?:staff|personnel)"),
    (RESOURCES, r"engineers?\b.{0,40}(?:degree|diploma|payroll|employ)|supervisor|manpower"),
    (WORK, r"similar|works? in hand|completion cert|work order|bar chart|site visit|programme"),
)


def area_of(
    check: str | None, documents: list[str], title: str, saved: dict[str, Any] | None = None
) -> str:
    """`saved`: the criterion's nit_evidence, where the AI's own choice may be kept."""
    if check in _BY_CHECK:
        return _BY_CHECK[check]
    for document in documents:
        if document in _BY_DOCUMENT:
            return _BY_DOCUMENT[document]
    if (saved or {}).get("area") in AREAS:
        return str((saved or {})["area"])
    if documents:
        return LEGAL
    for area, words in _WORDS:
        if re.search(words, title, re.IGNORECASE):
            return area
    return LEGAL
