"""Document types from domain/document_types.yaml, turned into JSON schemas for the model.

The YAML says, for example, `{name: turnover_by_fy, type: "map[fy -> amount_inr]"}`. We
turn each field type into a schema piece, and wrap every field as

    {"value": ..., "page": 1, "quote": "Rs. 58,00,000", "confidence": 0.95}

so each value comes with its evidence. Adding a document type or a field is a YAML change.

Strict structured outputs have two rules that shape this code: every object must list all
its properties as required (missing values are null instead), and objects can't have
arbitrary keys, so a "map" becomes a list of {key, value} rows that we turn back into a dict.
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.core.config import get_settings


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: str
    pattern: str | None = None
    hint: str = ""  # where the value stands or how it is written, told to the AI


# Words in field names that are on almost every page, so they say nothing about where a fact is.
GENERIC_WORDS = {"inr", "name", "date", "number", "value", "list", "map"}


@dataclass(frozen=True)
class DocType:
    id: str
    name: str
    issued_by: str
    fields: tuple[FieldSpec, ...]
    page_words: tuple[str, ...] = ()  # how its papers word the facts (picks pages to read)
    mark: str = ""  # what tells it from papers that look like it

    @property
    def label(self) -> str:
        """The name the AI chooses from when it sorts the pages of a file."""
        return f"{self.name} ({self.mark})" if self.mark else self.name

    def wanted_words(self) -> list[str]:
        """Words that mark a page holding this type's facts: its field names' words and its
        page_words, lower case. Used to pick the pages of a long document."""
        words = [w for f in self.fields for w in f.name.split("_") if len(w) > 2]
        words += [w.lower() for w in self.page_words]
        return list(dict.fromkeys(w for w in words if w not in GENERIC_WORDS))


@lru_cache
def load_document_types(path: Path | None = None) -> dict[str, DocType]:
    path = path or get_settings().domain_dir / "document_types.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    types: dict[str, DocType] = {}
    for item in raw["document_types"]:
        types[item["id"]] = DocType(
            id=item["id"],
            name=item["name"],
            issued_by=item.get("issued_by", ""),
            fields=tuple(
                FieldSpec(
                    name=f["name"],
                    type=str(f["type"]),
                    pattern=f.get("pattern"),
                    hint=f.get("hint", ""),
                )
                for f in item.get("fields", [])
            ),
            page_words=tuple(item.get("page_words", ())),
            mark=item.get("mark", ""),
        )
    return types


def _nullable(kind: str) -> dict[str, Any]:
    return {"type": [kind, "null"]}


def _scalar(key: str) -> dict[str, Any]:
    # Our naming rule: *_inr fields are rupee amounts, everything else is text.
    return _nullable("number") if key.endswith("_inr") else _nullable("string")


def _object(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


_MAP = re.compile(r"^map\[\s*(\w+)\s*->\s*(\w+)\s*\]$")
_LIST = re.compile(r"^list\[\{(.+)\}\]$")


def value_schema(field_type: str) -> dict[str, Any]:
    t = field_type.replace(" ", "")
    if t in ("string", "date", "datetime"):
        return _nullable("string")
    if t == "amount":
        return _nullable("number")
    if m := _MAP.match(field_type.strip()):
        key, value = m.groups()  # map[fy -> amount_inr]  ->  [{fy, amount_inr}, ...]
        return {
            "type": "array",
            "items": _object({key: _nullable("string"), value: _scalar(value)}),
        }
    if m := _LIST.match(t):
        keys = [k for k in m.group(1).split(",") if k]
        return {"type": "array", "items": _object({k: _scalar(k) for k in keys})}
    raise ValueError(f"unknown field type in document_types.yaml: {field_type!r}")


def extraction_schema(doc_type: DocType) -> dict[str, Any]:
    fields = {
        spec.name: _object(
            {
                "value": value_schema(spec.type),
                "page": _nullable("integer"),
                "quote": _nullable("string"),
                "confidence": {"type": "number"},
            }
        )
        for spec in doc_type.fields
    }
    return _object(
        {
            "fields": _object(fields),
            "issues": {"type": "array", "items": {"type": "string"}},
        }
    )


def classification_schema(type_ids: list[str]) -> dict[str, Any]:
    return _object(
        {
            "doc_type": {"type": "string", "enum": [*type_ids, "other"]},
            "confidence": {"type": "number"},
            "reason": {"type": "string"},
        }
    )


def map_rows_to_dict(field_type: str, rows: Any) -> Any:
    """[{fy: "2023-24", amount_inr: 5200000}, ...]  ->  {"2023-24": 5200000, ...}"""
    m = _MAP.match(field_type.strip())
    if not m or not isinstance(rows, list):
        return rows
    key, value = m.groups()
    return {row[key]: row[value] for row in rows if row.get(key) is not None}
