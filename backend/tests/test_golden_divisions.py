"""Published tenders of the divisions after South Mumbai, made again from their facts.

`fixtures/division_tenders.json` has the facts of each tender (with its real items, or one line
for them), `fixtures/published/` its text up to Schedule B, letters and digits only. See
test_golden_tenders.py, which does the same for South Mumbai.
"""

import gzip
import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.modules.clauses.importing import check_master, read_master
from app.modules.drafting.documents.assemble import Printed, pick
from app.modules.drafting.documents.division import (
    list_divisions,
    list_formats,
    list_work_types,
    templates_dir,
)
from app.modules.drafting.documents.generate import produce
from app.modules.drafting.documents.pdf_fill import pdf_text
from app.modules.drafting.documents.template import TenderTemplate, compose
from app.modules.drafting.documents.values import check_values
from app.modules.drafting.drafts import new_fields, with_rules
from tests.test_golden_tenders import found_in
from tests.test_word_documents import failed, needs_office

FIXTURES = Path(__file__).parent / "fixtures"
TENDERS: dict[str, Any] = json.loads((FIXTURES / "division_tenders.json").read_text("utf-8"))
FORMATS = [(d.id, f.key) for d in list_divisions() for f in list_formats(d.id)]

# tender: EMD, deposit, fee, time limit, liability from completion and from commissioning, as
# published (Dhule's liability is by kind of work: decided, see its corrections_A.md); the share
# of the published text; what must not be printed
PUBLISHED: dict[str, tuple[list[str], float, list[str]]] = {
    "dhule_2185": (["72000", "144000", "1180", "180 Days", "42 Months", "36 Months"], 0.95,
                   ["Nashik", "4 percent"]),
    "dhule_2296": (["12700", "25400", "590", "120 Days", "16 Months", "12 Months"], 0.95,
                   ["Nashik", "Diesel Generator"]),
    "nashik_3123": (["38100", "76200", "590", "3 Months", "15 Months", "12 Months"], 0.95,
                    ["Dhule", "4 percent"]),
    "kolhapur_133631": (["21200", "43000", "590", "120 Days", "60 Months", "64 Months"], 0.95,
                        ["Division Pune", "Balance Sheet", "Rs 200 per day"]),
    "kolhapur_131206": (["38400", "77000", "590", "120 Days", "12 Months", "16 Months"], 0.95,
                        ["Division Pune", "Balance Sheet"]),
    "chandrapur_389": (["10700", "22000", "590", "365 Days", "18 Months", "12 Months"], 0.93,
                       ["price variation", "no risk of drawing"]),
    "amravati_1540": (["137900", "276000", "1180", "300 Days", "18 Months", "12 Months"], 0.94,
                      ["existing hospital", "exceeds 10 month"]),
    "amravati_527": (["22000", "44000", "590", "180 Days", "18 Months", "12 Months"], 0.94,
                     ["Brihan Mumbai", "3000 units", "6,66,320"]),
}  # fmt: skip
RULED = ("emd", "security_deposit", "tender_fee", "time_limit", "defect_liability",
         "defect_liability_after")  # fmt: skip


def master(division: str, fmt: str) -> list[Any]:
    return read_master(templates_dir() / division / f"clauses_{fmt}.txt")


def printed(template: TenderTemplate) -> list[Printed]:
    assert template.setup is not None
    rows = [
        SimpleNamespace(
            section=c.section, sort_order=c.sort_order, match_all=c.flags["match_all"],
            work_types=c.labels, clause=c,
        )
        for c in master(template.id, template.setup.format.key)
    ]  # fmt: skip
    return [
        Printed(str(n), r.section, r.clause.title, r.clause.text, r.clause.flags["locked"],
                tuple(r.work_types))
        for n, r in enumerate(pick(rows, template.setup))
    ]  # fmt: skip


@pytest.mark.parametrize(("division", "fmt"), FORMATS)
def test_the_clauses_and_every_kind_of_work_can_be_used(division: str, fmt: str) -> None:
    assert check_master(division, fmt, master(division, fmt)) == []
    offices = [o for d in list_divisions() if d.id == division for o in d.offices]
    office = next(o.key for o in offices if o.format == fmt)
    works = [w.key for w in list_work_types(division)]
    alone = [w.key for w in list_work_types(division) if w.sub_work]
    for picked in [*([w] for w in alone), works]:
        assert compose(division, fmt, office, picked) is not None, picked


@pytest.mark.parametrize("tender", PUBLISHED)
def test_the_rules_give_the_published_amounts(tender: str) -> None:
    _, values = values_of(tender)
    assert [values[name] for name in RULED] == PUBLISHED[tender][0]


def values_of(tender: str) -> tuple[TenderTemplate, dict[str, Any]]:
    case = TENDERS[tender]
    template = compose(case["division"], case["format"], case["office"], case["works"])
    assert template is not None
    fields = new_fields(template)
    for row in fields["requirements"]["value"]:
        row["included"] = row["code"] not in case.get("untick", [])
    fields |= {k: {"value": v, "source": "officer"} for k, v in case["values"].items()}
    return template, {k: e["value"] for k, e in with_rules(fields, template).items()}


@needs_office
@pytest.mark.parametrize("tender", PUBLISHED)
def test_a_published_tender_can_be_made_again(tender: str) -> None:
    template, values = values_of(tender)
    assert check_values(template, values)[0] == {}
    made = produce(template, values, None, printed(template))
    assert made.ok, failed(made)
    text = " ".join(" ".join(pdf_text(made.files["dtp"])).split())
    _, least, faults = PUBLISHED[tender]
    for fault in faults:
        assert fault not in text, fault
    published = gzip.decompress((FIXTURES / f"published/{tender}.txt.gz").read_bytes()).decode()
    share = found_in(published, re.sub("[^a-z0-9]", "", text.lower()))
    assert share >= least, f"only {share:.1%} of the published text is in ours"
