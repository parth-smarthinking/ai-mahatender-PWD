"""Eight published South Mumbai tenders (notice 29 of 2026-27) made again from their facts.

`fixtures/published/<estimate>.txt.gz` is the published DTP up to Schedule B, letters and digits
only: the published PDFs run words together. Our DTP must hold nearly all of it, the amounts the
division worked out, and none of the faults of the published ones. What is missing on purpose:
the tables drawn anew, the corrected sentences and the clauses of other kinds of work
(domain/tender_templates/south_mumbai/corrections_*.md).
"""

import gzip
import re
from pathlib import Path
from typing import Any

import pytest

from app.modules.drafting.documents.generate import produce
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.values import check_values
from tests.test_word_documents import clauses_for, failed, item, needs_office, template_for
from tests.test_word_documents import values_for as facts_for

PUBLISHED = Path(__file__).parent / "fixtures/published"
PIECE = 28  # letters in a row that count as the same text
LIFT_AMC = (
    "Providing fully comprehensive maintenance for hydraulic lifts in Jal Kiran Bungalow and "
)
# estimate: office, kinds of work, items, facts, (EMD, deposit), share of the text found, faults
CASES: dict[str, tuple[Any, ...]] = {
    "4316": (
        "city", ["ei"], {"ei": [item(857092)]},
        {"estimate_no": "OW/C/HA/4316/2026-27",
         "name_of_work": "Supplying, installing, testing and commissioning of 98 inches display "
         "screen with allied acessories in Court Room No. 49 - 2nd floor, Main Building, Bombay "
         "High Court, Fort, Mumbai 32", "time_limit": "6 Months"},
        ("8571", "18000"), 0.92,
        ["180 Days", "4 Months", "outsourcing agency", "tests of lift", "Wakdewadi"],
    ),
    "5342": (
        "city", ["hvac"], {"hvac": [item(8474176)]},
        {"estimate_no": "OW/CESD/GT-42/5342/2026-27",
         "name_of_work": "Providing centralize HVAC System to Court Hall No. 1 and 2 at 3rd Floor "
         "of heritage building of Small Causes Court Mumbai"},
        ("84742", "170000"), 0.92,
        ["180 Days", "outsourcing agency", "tests of lift", "comprehensive maintenance"],
    ),
    "7045": (
        "malabar_hill", ["lift", "maintenance"], {"lift": [item(1264704)]},
        {"estimate_no": "ATL / MH / RB / 7045 / of 2026-27",
         "name_of_work": LIFT_AMC + "Banquette hall at Raj Bhavan, Mumbai (For 3 years)"},
        ("12,700", "26,000"), 0.95, ["8,68,020", "868020", "13 Years", "City Elect"],
    ),
    "7046": (
        "malabar_hill", ["fire", "maintenance"], {"fire": [item(3500604)]},
        {"estimate_no": "OW / MH / RB / 7046 / of 2026-27",
         "name_of_work": "Providing fully comprehensive maintenance contract for Fire Alarm, Fire "
         "Fighting System and PA System of all VVIP Bunglows at Lok Bhavan, Mumbai.( For 3 years)"},
        ("35,100", "71,000"), 0.94, ["868020", "13 Years", "tests of lift", "Jal Vihar"],
    ),
    "9002": (
        "navin_vidhan_bhavan", ["manpower"], {"manpower": [item(1084356)]},
        {"estimate_no": "MP/NVB/TB/9002/2026-27", "call_no": "2",
         "name_of_work": "Providing AC technician and assistant to AC technician on Contract basis "
         "for Tower building of Navin Vidhan Bhavan Mumbai.(For 6 Months)"},
        ("10,900", "22,000"), 0.93, ["last 3 Months", "tests of lift", "comprehensive maintenance"],
    ),
    "1829": (
        "mantralaya", ["hvac"], {"hvac": [item("3795555.90")]},
        {"estimate_no": "SR/MESD/MLA./1829/2026-27", "deposit_months": "18",
         "name_of_work": "Providing renovation with VRF type Air Conditioning system in room for "
         "desk no-16A, 16B, 28A at Maharashtra Police Headquarter office, Colaba Mumbai."},
        ("37956", "76000"), 0.95, ["outsourcing agency", "Lift Contractor"],
    ),
    "1023": (
        "mantralaya", ["lift", "maintenance"], {"lift": [item(46119, 24)]},
        {"estimate_no": "CR/MESD/MS/1023/2026-27", "deposit_months": "18", "call_no": "4",
         "time_limit": "1 Year",
         "name_of_work": "Providing semi comphrehensive annual maintenance for OTIS make 2 nos. of "
         "Lifts installed in Air India building, Nariman Point, Mumbai (for 1 year)"},
        ("11069", "23000"), 0.90, ["outsourcing agency", "ADDITIONAL TECHNICAL SPECIFICATIONS"],
    ),
    "1571": (
        "mantralaya", ["manpower"], {"manpower": [item(1044, 900)]},
        {"estimate_no": "MP/MESD/MLA/1571/2026-27", "deposit_months": "8", "call_no": "2",
         "name_of_work": "Providing services of temporary services of Lift Operator for Operating "
         "Lifts at Vibhawari, Govt. Residential buildings at Dinsha Waccha Road, Mumbai"},
        ("9396", "19000"), 0.90, ["ADDITIONAL TECHNICAL SPECIFICATIONS", "Lift Contractor"],
    ),
}  # fmt: skip


def found_in(published: str, ours: str) -> float:
    """The share of the published letters that are in ours, in pieces of PIECE in a row."""
    have = {ours[i : i + PIECE] for i in range(len(ours) - PIECE + 1)}
    covered = bytearray(len(published))
    for i in range(len(published) - PIECE + 1):
        if published[i : i + PIECE] in have:
            covered[i : i + PIECE] = b"\x01" * PIECE
    return sum(covered) / len(published)


@needs_office
@pytest.mark.parametrize("estimate", CASES)
def test_a_published_tender_can_be_made_again(estimate: str) -> None:
    office, works, items, facts, (emd, deposit), least, faults = CASES[estimate]
    template = template_for(works, office)
    values = facts_for(template, items, **facts)
    errors, _ = check_values(template, values)
    assert errors == {}
    made = produce(template, values, None, clauses_for(template))
    assert made.ok, failed(made)

    text = " ".join(" ".join(pdf_text(made.files["dtp"])).split())
    assert f"{emd}/-" in text and f"{deposit}/-" in text
    for fault in faults:
        assert fault not in text, fault
    published = gzip.decompress((PUBLISHED / f"{estimate}.txt.gz").read_bytes()).decode()
    share = found_in(published, re.sub("[^a-z0-9]", "", text.lower()))
    assert share >= least, f"only {share:.1%} of the published text is in ours"
