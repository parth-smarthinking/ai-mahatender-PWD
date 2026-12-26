"""A tender template version: what the officer must give and where each value is printed.

Templates live in domain/tender_templates/<id>_v<version>/template.yaml next to the blank
files. A version never changes once used; a new format is a new folder.
"""

import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from app.core.config import get_settings
from app.modules.drafting.documents.items import COLUMNS


@dataclass(frozen=True)
class FieldDef:
    name: str
    label: str
    type: str  # text | amount | datetime
    required: bool = True
    default: str | None = None
    pattern: str | None = None
    max_length: int | None = None
    example: str | None = None
    help: str | None = None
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

    @property
    def key(self) -> str:
        return f"{self.id}_v{self.version}"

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


def templates_dir() -> Path:
    return Path(get_settings().domain_dir) / "tender_templates"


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
    fields = [
        FieldDef(**f, columns=COLUMNS if f["type"] == "items" else None) for f in raw["fields"]
    ]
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
