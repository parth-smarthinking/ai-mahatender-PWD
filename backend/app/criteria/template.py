"""Criteria templates: domain/criteria_template_<work_category>.yaml.

The YAML is read into Pydantic models, so a broken template (missing field, unknown check,
evidence type that doesn't exist, duplicate code) fails loudly at load time with a clear
message, instead of producing odd criteria on a real tender.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.config import get_settings
from app.criteria.checks import CHECKS, validate_params
from app.criteria.doc_types import load_document_types
from app.models import CriterionMethod

PREFIX = "criteria_template_"


class TemplateCriterion(BaseModel):
    model_config = ConfigDict(extra="ignore")  # notes like `meaning:` are for people

    code: str
    check: str
    title: str
    method: CriterionMethod
    evidence: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)
    rule: str | None = None
    formula: str | None = None
    verify: bool = False

    @property
    def rule_text(self) -> str | None:
        parts = [p.strip() for p in (self.formula, self.rule) if p]
        return "\n".join(parts) or None


class CriteriaTemplate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    work_category: str
    version: str | float
    defaults: dict[str, Any] = Field(default_factory=dict)
    criteria: list[TemplateCriterion]

    @model_validator(mode="after")
    def _consistent(self) -> "CriteriaTemplate":
        codes = [c.code for c in self.criteria]
        if len(codes) != len(set(codes)):
            raise ValueError("criterion codes must be unique")
        known_docs = set(load_document_types())
        for c in self.criteria:
            if c.check not in CHECKS:
                raise ValueError(f"{c.code}: unknown check '{c.check}'")
            if missing := set(c.evidence) - known_docs:
                raise ValueError(f"{c.code}: unknown evidence document types {sorted(missing)}")
            if problems := validate_params(c.check, self.params_for(c)):
                raise ValueError(f"{c.code}: {'; '.join(problems)}")
        return self

    def params_for(self, criterion: TemplateCriterion) -> dict[str, Any]:
        """The criterion's params plus the template defaults its check uses, so each saved
        criterion is complete on its own (no hidden dependency on the template later)."""
        check = CHECKS[criterion.check]
        defaults = {k: self.defaults[k] for k in check.default_keys if k in self.defaults}
        return {**defaults, **criterion.params}


def _path(work_category: str) -> Path:
    return get_settings().domain_dir / f"{PREFIX}{work_category}.yaml"


@lru_cache
def load_template(work_category: str) -> CriteriaTemplate | None:
    path = _path(work_category)
    if not path.exists():
        return None
    return CriteriaTemplate.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def available_templates() -> list[str]:
    folder = get_settings().domain_dir
    return sorted(p.stem.removeprefix(PREFIX) for p in folder.glob(f"{PREFIX}*.yaml"))
