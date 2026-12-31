"""A division's own files: its offices and money rules, its DTP formats and its kinds of work.

    domain/tender_templates/<division>/
        division.yaml          offices, money rules, place names
        format_<X>.yaml        the form of one DTP format, its sections in order, its BOQ
        format_<X>.docx        page size, fonts, header and footer of that format
        work_types/<key>.yaml  what one kind of work adds: questions, papers, usual periods
        boq.xls                the NIC BOQ blank

The text itself is not here: it is in the `clauses` table. A mistake in a file stops loading
with the name of the file, instead of making an odd tender.
"""

import re
from functools import cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import get_settings
from app.criteria.checks import CHECKS, validate_params
from app.modules.drafting.documents.look import Looks

_KEY = r"[A-Za-z0-9_-]{1,60}"  # it names a file and may come from a request


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Office(_File):
    key: str
    format: str
    name: str
    signature: str
    site_area: str  # the sub-division named in the site-visit report
    fee_wording: str  # with {fee} (GST included) and {fee_base}
    emd_rounding: Literal["rupee", "hundred", "thousand"]
    money_style: Literal["plain", "indian"] = "plain"  # 857092 or 8,57,092


class SecurityDeposit(_File):
    percent: float
    round_up_to: int
    # emd: the percentage is taken of the earnest money, already rounded up: twice (200) of it
    # is the 2% deposit of Dhule and Nashik
    of: Literal["cost", "emd"] = "cost"


class FeeSlab(_File):
    upto: int | None  # None: no upper limit
    fee: int  # before GST


class MoneyRules(_File):
    emd_percent: float
    security_deposit: SecurityDeposit
    sd_split: Literal["half_initial_half_bills"]
    tender_fee_slabs: list[FeeSlab]
    gst_percent: float

    @model_validator(mode="after")
    def _slabs_cover_every_cost(self) -> "MoneyRules":
        limits = [s.upto for s in self.tender_fee_slabs]
        known = [x for x in limits[:-1] if x is not None]
        if not limits or limits[-1] is not None or len(known) != len(limits) - 1:
            raise ValueError("tender_fee_slabs: only the last slab has no limit (upto: null)")
        if known != sorted(set(known)):
            raise ValueError("tender_fee_slabs must go up")
        return self


class Division(_File):
    id: str
    title: str
    department_words: list[str] = Field(default_factory=list)  # in the name of its department
    offices: list[Office]
    money_rules: MoneyRules
    place_names: list[str] = Field(default_factory=list)

    def office(self, key: str) -> Office | None:
        return next((o for o in self.offices if o.key == key), None)


class Section(_File):
    key: str
    title: str
    page_break: bool = True  # starts on a new page
    in_index: bool = True
    # In the index, sections with the same number stand together under it: 1 (i), 1 (ii)
    number: str = ""
    index_title: str = ""  # when the index words it differently


class Column(_File):
    key: Literal["number", "quantity", "item", "rate", "rate_words", "unit", "amount"]
    title: str
    width: float  # its share of the page's width


class ScheduleB(_File):
    """How the division prints its list of items."""

    columns: list[Column] = [
        Column(key="number", title="Sr. No.", width=7),
        Column(key="quantity", title="Quantity", width=10),
        Column(key="item", title="Item of work", width=47),
        Column(key="rate", title="Rate (Rs.)", width=13),
        Column(key="unit", title="Unit", width=9),
        Column(key="amount", title="Amount (Rs.)", width=14),
    ]
    sub_work: str = "Sub-Work {n}: {title}"
    sub_total: str = "Total of Sub-Work {n}"
    total: str = "Total"
    grand_total: str = "Grand total of all sub-works"
    say: str = "Say"
    words: str = "{words}"  # the total in words, e.g. "TOTAL AMOUNT (in words) {words}"
    words_upper: bool = False

    @model_validator(mode="after")
    def _has_what_a_bidder_needs(self) -> "ScheduleB":
        keys = [c.key for c in self.columns]
        if len(keys) != len(set(keys)) or not {"item", "rate", "amount"} <= set(keys):
            raise ValueError("schedule_b: each column once, with item, rate and amount")
        return self


class Boq(_File):
    file: str
    title: str
    # NIC's percentage BOQ has one line with the whole amount: 78 of the 81 tenders looked at,
    # and every one of this division. Schedule B itself is in the DTP.
    rows: Literal["single"] = "single"
    title_room: int  # characters the blank has for the estimate number and name of work
    cells: list[dict[str, Any]]


class Registration(_File):
    """Who may bid, where the form has only the class of the electrical contractor and a kind of
    work asks for more (its eligibility), or for a licence of its own instead of the class."""

    code: str  # the requirement that asks for the class
    full: str  # with {class_of_contractor}
    column: str  # the same in the notice's narrow column
    bidders: str  # the same in the notice's sentence
    several: str  # that sentence when more than the class is asked for


class SecondPeriod(_File):
    """Parts that have a liability period of their own in every tender, in a box of the form."""

    field: str  # from completion; "<field>_after" is the one after commissioning
    text: str  # "LED Fitting, switch & Socket, CCTV"
    with_works: bool = False  # the works picked that have it are named after the text


class DtpFormat(_File):
    key: str
    title: str
    style: str  # the .docx with page size, fonts, header and footer
    header: str = ""  # printed on every page: left out when the text of a page is compared
    footer: str = ""
    fields: list[dict[str, Any]]
    steps: list[dict[str, Any]]
    sections: list[Section]
    boq: Boq
    schedule_b: ScheduleB = Field(default_factory=ScheduleB)
    look: Looks = Field(default_factory=Looks)  # fonts, spacing and tables, as published
    # Clause 20 gives one period from completion and one from commissioning. In some divisions
    # one of them is the usual period with the time limit added: 120 days and 60 months, 64.
    time_limit_added_to: Literal["defect_liability", "defect_liability_after"] | None = None
    requirements: list["Requirement"] = Field(default_factory=list)  # whatever the work is
    # The usual text of class_of_contractor, with {licences} from the kinds of work
    eligibility: str = ""
    registration: Registration | None = None
    second_period: SecondPeriod | None = None
    # Standard wording that has a work type's word in another sense ("all leads and lifts")
    allowed_phrases: list[str] = Field(default_factory=list)

    def section(self, key: str) -> Section | None:
        return next((s for s in self.sections if s.key == key), None)

    @model_validator(mode="after")
    def _has_a_notice(self) -> "DtpFormat":
        keys = [s.key for s in self.sections]
        if len(keys) != len(set(keys)) or "notice" not in keys:
            raise ValueError("sections: each key once, and one of them 'notice'")
        return self


class Period(_File):
    value: float
    unit: Literal["days", "months", "years"]

    @property
    def days(self) -> float:
        return self.value * {"days": 1, "months": 30, "years": 365}[self.unit]

    @property
    def text(self) -> str:
        """ "6 Months", "1 Year"."""
        name = self.unit.capitalize()
        return f"{self.value:g} {name[:-1] if self.value == 1 else name}"


class Requirement(_File):
    """A paper or a condition for bidders: a row of the DTP's table, a criterion of the tender."""

    code: str = Field(pattern=r"^[A-Z][0-9]{1,3}$")
    title: str
    check: str | None = None  # None: judged by hand or by the AI
    documents: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    limits: dict[str, tuple[float, float]] = Field(default_factory=dict)
    formats: list[str] = Field(default_factory=list)  # asked only in these; none: in every one

    @model_validator(mode="after")
    def _known_check(self) -> "Requirement":
        if self.check is not None and self.check not in CHECKS:
            raise ValueError(f"{self.code}: unknown check '{self.check}'")
        if problems := validate_params(self.check, self.params):
            raise ValueError(f"{self.code}: {'; '.join(problems)}")
        return self


class Periods(_File):
    """Usual periods that differ in one DTP format."""

    time_limit: Period | None = None
    defect_liability: Period | None = None
    after_commissioning: Period | None = None


class WorkType(_File):
    key: str
    title: str
    short: str = ""  # as the DTP names it in a list: "Providing CCTV System, Lift Works"
    time_limit: Period
    defect_liability: Period  # from the completion of the work
    after_commissioning: Period  # clause 20 gives both; whichever ends first counts
    manpower: bool = False  # also prints the clauses labelled "manpower"
    # False: it says how the others are done (a maintenance contract) and has no items itself
    sub_work: bool = True
    sets_periods: bool = False  # its periods count, not the longest of all works picked
    # Beside another work it is one of the parts with a period of their own (second_period)
    in_second_period: bool = False
    eligibility: str = ""  # the licence or registration it needs, as in the notice's last column
    words: list[str] = Field(default_factory=list)  # not allowed in a tender without this work
    fields: list[dict[str, Any]] = Field(default_factory=list)
    steps: list[dict[str, Any]] = Field(default_factory=list)
    item_presets: list[dict[str, Any]] = Field(default_factory=list)
    requirements: list[Requirement] = Field(default_factory=list)
    # Papers of the format it does not ask for: left out when no other work picked needs them
    not_asked: list[str] = Field(default_factory=list)
    by_format: dict[str, Periods] = Field(default_factory=dict)

    def in_format(self, fmt: str) -> "WorkType":
        """As it is in one DTP format of the division."""
        own = self.by_format.get(fmt)
        periods = {n: getattr(own, n) for n in Periods.model_fields} if own else {}
        asked = [r for r in self.requirements if not r.formats or fmt in r.formats]
        changes = {n: p for n, p in periods.items() if p is not None}
        return self.model_copy(update={**changes, "requirements": asked})


def templates_dir() -> Path:
    return Path(get_settings().domain_dir) / "tender_templates"


def _read[T: BaseModel](path: Path, model: type[T]) -> T | None:
    if not path.is_file():
        return None
    try:
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except ValidationError as exc:
        raise ValueError(f"{path.parent.name}/{path.name}: {exc}") from exc


def division_folder(division: str) -> Path:
    return templates_dir() / division


@cache
def load_division(division: str) -> Division | None:
    if not re.fullmatch(_KEY, division):
        return None
    found = _read(division_folder(division) / "division.yaml", Division)
    if found is not None and found.id != division:
        raise ValueError(f"{division}/division.yaml says it is '{found.id}'")
    return found


@cache
def load_format(division: str, key: str) -> DtpFormat | None:
    if not (re.fullmatch(_KEY, division) and re.fullmatch(_KEY, key)):
        return None
    found = _read(division_folder(division) / f"format_{key}.yaml", DtpFormat)
    return found if found is None or found.key == key else None


@cache
def load_work_type(division: str, key: str) -> WorkType | None:
    if not (re.fullmatch(_KEY, division) and re.fullmatch(_KEY, key)):
        return None
    found = _read(division_folder(division) / "work_types" / f"{key}.yaml", WorkType)
    return found if found is None or found.key == key else None


def _stems(folder: Path, pattern: str) -> list[str]:
    return sorted(p.stem for p in folder.glob(pattern))


def list_divisions() -> list[Division]:
    root = templates_dir()
    names = sorted(p.parent.name for p in root.glob("*/division.yaml")) if root.is_dir() else []
    return [d for d in map(load_division, names) if d is not None]


def list_formats(division: str) -> list[DtpFormat]:
    keys = [s.removeprefix("format_") for s in _stems(division_folder(division), "format_*.yaml")]
    return [f for f in (load_format(division, k) for k in keys) if f is not None]


def list_work_types(division: str) -> list[WorkType]:
    keys = _stems(division_folder(division) / "work_types", "*.yaml")
    return [w for w in (load_work_type(division, k) for k in keys) if w is not None]
