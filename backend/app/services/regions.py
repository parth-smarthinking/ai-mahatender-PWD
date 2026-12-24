"""PWD regions (domain/regions.yaml) and a plain-text guess of a tender's region. No AI.

The guess counts whole-word mentions of each region's district names (English, old names,
Marathi) in the text; the region mentioned most wins, ties go to the one mentioned first.
Nothing found: None, and the officer chooses.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

import yaml

from app.core.config import get_settings


@dataclass(frozen=True)
class Region:
    code: str
    name: str
    name_mr: str
    pattern: re.Pattern[str]  # any of its district names, as a whole word


@lru_cache
def load_regions() -> dict[str, Region]:
    raw = yaml.safe_load((get_settings().domain_dir / "regions.yaml").read_text(encoding="utf-8"))
    regions: dict[str, Region] = {}
    for item in raw["regions"]:
        names = sorted(
            {n for d in item.get("districts", []) for n in d["names"]}, key=len, reverse=True
        )
        # Whole words only ("Pune" must not match inside another word). Devanagari letters
        # count as word characters too, so a Marathi name is not matched inside a longer one.
        alternatives = "|".join(re.escape(n) for n in names)
        edge = r"[\wऀ-ॿ]"
        pattern = re.compile(rf"(?<!{edge})(?:{alternatives})(?!{edge})", re.I)
        name_mr = item.get("name_mr", "")
        regions[item["code"]] = Region(item["code"], item["name"], name_mr, pattern)
    return regions


def region_codes() -> set[str]:
    return set(load_regions())


def guess_region(*texts: str | None) -> str | None:
    """The region whose districts the text names most often; None if it names none."""
    text = "\n".join(t for t in texts if t)
    if not text:
        return None
    best: tuple[int, int, str] | None = None  # (-count, first position, code)
    for code, region in load_regions().items():
        hits = list(region.pattern.finditer(text))
        if hits:
            key = (-len(hits), hits[0].start(), code)
            best = key if best is None or key < best else best
    return best[2] if best else None
