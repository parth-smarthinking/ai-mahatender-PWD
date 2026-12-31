"""A tender template version: what the officer must give and where each value is printed.

Two kinds:
  * the old ones, domain/tender_templates/<id>_v<version>/template.yaml next to blank files made
    from one real tender; values are stamped on them. Only drafts begun with one still use it.
  * composed ones (`compose`): a division's DTP format joined with the kinds of work picked for
    one draft (division.py). Their text comes from the clauses table.
"""

import re
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from app.modules.drafting.documents.division import (
    Division,
    DtpFormat,
    Office,
    Requirement,
    WorkType,
    division_folder,
    load_division,
    load_format,
    load_work_type,
    templates_dir,
)
from app.modules.drafting.documents.items import COLUMNS

ENGINE_STAMP, ENGINE_WORD = "stamp", "word"
# Fields a rule fills in (rules.py); the officer may put another value in their place.
CALCULATED = (
    "estimated_cost", "emd", "security_deposit", "sd_initial", "sd_from_bills", "tender_fee",
    "time_limit", "defect_liability", "defect_liability_after",
)  # fmt: skip


@dataclass(frozen=True)
class FieldDef:
    name: str
    label: str
    type: str  # text | amount | datetime | items | requirements
    required: bool = True
    default: str | None = None
    pattern: str | None = None
    max_length: int | None = None
    example: str | None = None
    help: str | None = None
    # type "text": the values to pick from, [{value, label}]; a drop-down instead of a box
    options: list[dict[str, str]] | None = None
    # type "text": "meeting" asks applicable or not, then the date, time and place
    widget: str | None = None
    # type "items": the columns of each row (see tender_docs/items.py)
    columns: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class DocumentDef:
    key: str  # dtp | notice | boq
    title: str
    file: str  # the blank; "" for a document made from pages of another ("source")
    format: str  # pdf | xls
    slots: list[dict[str, Any]] = field(default_factory=list)
    cells: list[dict[str, Any]] = field(default_factory=list)
    must_not_contain: list[str] = field(default_factory=list)
    # pages drawn from the officer's items, put in after page "after" (Schedule B, specs)
    estimate_pages: dict[str, Any] | None = None
    # {document, pages}: this document is those pages of another, already filled one
    source: dict[str, Any] | None = None


@dataclass(frozen=True)
class StepDef:
    """One page of the form: a few fields the officer fills together."""

    key: str
    title: str
    fields: list[str]
    help: str | None = None


@dataclass(frozen=True)
class Setup:
    """What the officer picked at the start of a draft."""

    division: Division
    format: DtpFormat
    office: Office
    work_types: list[WorkType]  # in the order picked

    @property
    def sub_works(self) -> list[WorkType]:
        """Those with their own items, each a part of Schedule B."""
        return [w for w in self.work_types if w.sub_work]

    @property
    def labels(self) -> set[str]:
        """The clause labels these kinds of work have."""
        extra = {"manpower"} if any(w.manpower for w in self.work_types) else set()
        return {w.key for w in self.work_types} | extra

    @property
    def work_names(self) -> str:
        """The works picked, as the DTP lists them: "AMC, E.I."."""
        ordered = sorted(self.work_types, key=lambda w: w.sub_work)  # how it is done comes first
        named = [w.short for w in ordered if w.short]  # one without a name is part of the others
        return ", ".join(named or [w.title for w in ordered])

    def is_asked(self, code: str) -> bool:
        """False for a paper of the format that none of the works picked needs."""
        return not self.sub_works or any(code not in w.not_asked for w in self.sub_works)

    def requirements(self) -> list[Requirement]:
        """The format's papers and those of every kind of work, each code once, with the
        stricter limit."""
        out: dict[str, Requirement] = {}
        for item in [
            *(r for r in self.format.requirements if self.is_asked(r.code)),
            *(r for w in self.work_types for r in w.requirements),
        ]:
            known = out.get(item.code)
            item = _named(item, self.work_names)
            out[item.code] = item if known is None else _stricter(known, item)
        # C1, C2 .. before X1, X2 ..: the bidder must submit them in the order they are listed
        return sorted(out.values(), key=lambda r: (r.code[0], int(r.code[1:] or 0), r.code))


# A higher number asks more of a bidder, except for these.
_LOWER_IS_STRICTER = ("M", "similar_work_lookback_years")


def _named(item: Requirement, works: str) -> Requirement:
    """With the works picked in the place of {works}, in its title and its texts."""
    params = {k: v.replace("{works}", works) if isinstance(v, str) else v
              for k, v in item.params.items()}  # fmt: skip
    title = item.title.replace("{works}", works)
    return item.model_copy(update={"title": title, "params": params})


def _stricter(a: Requirement, b: Requirement) -> Requirement:
    params = {**b.params, **a.params}
    for name in a.params.keys() & b.params.keys():
        pair = (a.params[name], b.params[name])
        if all(isinstance(x, int | float) and not isinstance(x, bool) for x in pair):
            params[name] = min(pair) if name in _LOWER_IS_STRICTER else max(pair)
        elif all(isinstance(x, str) for x in pair) and pair[0] != pair[1]:
            params[name] = " or ".join(pair)  # e.g. what counts as similar work
    documents = list(dict.fromkeys([*a.documents, *b.documents]))
    update = {"check": a.check or b.check, "params": params, "documents": documents,
              "limits": {**b.limits, **a.limits}}  # fmt: skip
    return a.model_copy(update=update)


@dataclass(frozen=True)
class TenderTemplate:
    id: str
    version: int
    title: str
    division: str
    work_category: str
    folder: Path
    fields: list[FieldDef]
    documents: dict[str, DocumentDef]
    blocks: dict[str, list[dict[str, Any]]]
    warnings: list[dict[str, str]]
    steps: list[StepDef] = field(default_factory=list)
    # characters the BOQ has for "Est. No. .. : name of work" (checked before generating)
    title_room: int | None = None
    setup: Setup | None = None  # only for a composed template

    @property
    def key(self) -> str:
        if self.setup:
            return f"{self.setup.division.id}/{self.setup.format.key}"
        return f"{self.id}_v{self.version}"

    @property
    def engine(self) -> str:
        return ENGINE_WORD if self.setup else ENGINE_STAMP

    def field(self, name: str) -> FieldDef:
        return next(f for f in self.fields if f.name == name)

    @property
    def old_tender(self) -> list[str]:
        """Details of the tender the blanks were made from; no document may print them."""
        return [text for doc in self.documents.values() for text in doc.must_not_contain]

    def slots(self, doc: str) -> list[dict[str, Any]]:
        """The document's slots with shared blocks ("use: notice_page_1") expanded."""
        out: list[dict[str, Any]] = []
        for slot in self.documents[doc].slots:
            if "use" in slot:
                out.extend({**s, "page": slot["page"]} for s in self.blocks[slot["use"]])
            else:
                out.append(slot)
        return out

    def blank(self, doc: str) -> bytes:
        return (self.folder / self.documents[doc].file).read_bytes()


@cache
def load_tender_template(key: str) -> TenderTemplate | None:
    """key = "<id>_v<version>", e.g. "south_mumbai_b1_v1"."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key):  # it names a folder and may be typed
        return None
    folder = templates_dir() / key
    path = folder / "template.yaml"
    if not path.is_file():
        return None
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    fields = field_defs(raw["fields"])
    steps = _steps(raw, [f.name for f in fields], key)
    return TenderTemplate(
        id=raw["id"],
        version=int(raw["version"]),
        title=raw["title"],
        division=raw["division"],
        work_category=raw["work_category"],
        folder=folder,
        fields=fields,
        steps=steps,
        documents={
            k: DocumentDef(
                key=k,
                title=d["title"],
                file=d.get("file", ""),
                format=d["format"],
                slots=d.get("slots", []),
                cells=d.get("cells", []),
                must_not_contain=d.get("must_not_contain", []),
                estimate_pages=d.get("estimate_pages"),
                source=d.get("from"),
            )
            for k, d in raw["documents"].items()
        },
        blocks=raw.get("blocks", {}),
        warnings=raw.get("warnings", []),
        title_room=raw.get("title_room"),
    )


def field_defs(raw: list[dict[str, Any]]) -> list[FieldDef]:
    return [FieldDef(**f, columns=COLUMNS if f["type"] == "items" else None) for f in raw]


def compose(division: str, fmt: str, office: str, work_types: list[str]) -> TenderTemplate | None:
    """The form and the documents for one draft's setup. None if any part of it is unknown, or
    the office uses another format."""
    found_division, found_format = load_division(division), load_format(division, fmt)
    if found_division is None or found_format is None:
        return None
    found_office = found_division.office(office)
    works = [w for w in (load_work_type(division, k) for k in work_types) if w is not None]
    if (
        found_office is None
        or found_office.format != found_format.key
        or not any(w.sub_work for w in works)
        or len(works) != len(work_types)
        or len(set(work_types)) != len(work_types)
    ):
        return None
    works = [w.in_format(fmt) for w in works]
    setup = Setup(found_division, found_format, found_office, works)
    key = f"{division}/{fmt}"
    fields = field_defs([*found_format.fields, *(f for w in works for f in w.fields)])
    if found_format.eligibility:
        licences = " & ".join(dict.fromkeys(w.eligibility for w in works if w.eligibility))
        usual = found_format.eligibility.format(licences=licences)
        fields = [
            replace(f, default=usual) if f.name == "class_of_contractor" else f for f in fields
        ]
    names = [f.name for f in fields]
    if len(names) != len(set(names)):
        raise ValueError(f"{key} with {work_types}: a field is defined twice")
    if missing := {*CALCULATED, "items", "requirements"} - set(names):
        raise ValueError(f"{key}: format_{fmt}.yaml has no field {sorted(missing)}")
    # The questions of each kind of work come after the format's own "work" step.
    steps = list(found_format.steps)
    at = next((i + 1 for i, s in enumerate(steps) if s["key"] == "work"), len(steps))
    steps[at:at] = [s for w in works for s in w.steps]
    boq = found_format.boq
    return TenderTemplate(
        id=division,
        version=1,
        title=f"{found_division.title} - {found_format.title}",
        division=found_division.title,
        work_category="pwd_electrical",
        folder=division_folder(division),
        fields=fields,
        steps=_steps({"steps": steps}, names, key),
        documents={
            "dtp": DocumentDef("dtp", "Draft Tender Paper (DTP)", "", "pdf"),
            "dtp_docx": DocumentDef("dtp_docx", "Draft Tender Paper (Word)", "", "docx"),
            "notice": DocumentDef("notice", "E-tender notice", "", "pdf"),
            "notice_docx": DocumentDef("notice_docx", "E-tender notice (Word)", "", "docx"),
            "boq": DocumentDef("boq", boq.title, boq.file, "xls", cells=boq.cells),
        },
        blocks={},
        warnings=[],
        title_room=boq.title_room,
        setup=setup,
    )


def _steps(raw: dict[str, Any], names: list[str], key: str) -> list[StepDef]:
    """The form's steps. Without a "steps:" list the whole form is one step. A field left out
    or listed twice is a mistake in the template, so loading stops instead of hiding it."""
    if not raw.get("steps"):
        return [StepDef(key="details", title="Tender details", fields=names)]
    steps = [StepDef(**s) for s in raw["steps"]]
    listed = [n for s in steps for n in s.fields]
    if sorted(listed) != sorted(names):
        missing = set(names) - set(listed)
        unknown = set(listed) - set(names)
        twice = {n for n in listed if listed.count(n) > 1}
        raise ValueError(
            f"Template {key}: steps must list every field once "
            f"(missing {sorted(missing)}, unknown {sorted(unknown)}, twice {sorted(twice)})"
        )
    return steps


def list_tender_templates() -> list[TenderTemplate]:
    root = templates_dir()
    if not root.is_dir():
        return []
    found = (load_tender_template(p.name) for p in sorted(root.iterdir()) if p.is_dir())
    return [t for t in found if t is not None]
