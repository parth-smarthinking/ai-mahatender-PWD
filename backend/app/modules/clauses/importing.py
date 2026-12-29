"""Read a cleaned master of a DTP format into the clauses table.

The master is a Word file (.docx) or a text file, in which every clause starts with a line

    [[clause section=conditions title="Clause 20 - Defect liability" labels=lift,cctv locked=no]]

followed by its text in the markup of drafting/documents/markup.py. In a Word file bold text,
centred lines and tables become that markup by themselves. Attributes: section and title are
required; labels (default: none, for every work), locked, match_all and active are optional.

A clause's place is its position in its section, so the file can be imported again after a
correction. A clause someone changed in the app since is left alone unless `overwrite` is set.
"""

import io
import shlex
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.table import Table
from docx.text.paragraph import Paragraph
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Clause, ClauseLabel
from app.modules.clauses.rules import clause_problems, format_of
from app.modules.clauses.service import GAP, apply_changes, snapshot
from app.services.audit import record_audit

_YES_NO = {"yes": True, "no": False}
_FLAGS = {"locked": False, "match_all": False, "active": True}


class MasterError(ValueError):
    """The file can't be imported; every problem is listed, with its line."""


@dataclass
class Read:
    section: str
    title: str
    line: int
    labels: list[str] = field(default_factory=list)
    flags: dict[str, bool] = field(default_factory=dict)
    lines: list[str] = field(default_factory=list)
    sort_order: int = 0

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip("\n")


@dataclass
class Report:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    kept: list[str] = field(default_factory=list)  # changed in the app: not overwritten
    not_in_file: list[str] = field(default_factory=list)  # in the database only


def _bold(paragraph: Paragraph) -> str:
    """The paragraph's text with ** around bold runs (never around spaces only)."""
    parts: list[list[Any]] = []
    for run in paragraph.runs:
        bold = bool(run.bold) and bool(run.text.strip())
        if parts and parts[-1][1] == bold:
            parts[-1][0] += run.text
        else:
            parts.append([run.text, bold])
    out = ""
    for text, bold in parts:
        core = text.strip()
        out += text.replace(core, f"**{core}**", 1) if bold else text
    return out


def docx_lines(data: bytes) -> list[str]:
    """A Word master as lines of markup. A list that Word numbers by itself has no number in
    its text, so such a paragraph is refused: type the numbers instead."""
    out: list[str] = []
    for part in docx.Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(part, Table):
            out.append("")
            for row in part.rows:
                cells = [" ".join(_bold(p) for p in c.paragraphs).split() for c in row.cells]
                out.append("| " + " | ".join(" ".join(c) for c in cells) + " |")
            out.append("")
            continue
        text = _bold(part).strip()
        numbered = part._p.pPr is not None and part._p.pPr.numPr is not None
        if numbered and text:
            raise MasterError(f"Word numbers this line by itself, type its number: {text[:80]}")
        plain = text.replace("**", "")
        if plain.startswith("[[clause"):
            out.append(plain)
        elif part.alignment == WD_ALIGN_PARAGRAPH.CENTER and text:
            out += ["", f"> {text}"]
        else:
            out += ["", text]
    return out


def _marker(line: str, number: int) -> Read:
    try:
        given = dict(part.split("=", 1) for part in shlex.split(line[len("[[clause") : -2]))
    except ValueError:
        raise MasterError(f"line {number}: can't read {line}") from None
    unknown = set(given) - {"section", "title", "labels", *_FLAGS}
    if unknown or not given.get("section") or not given.get("title"):
        raise MasterError(f"line {number}: needs section and title, nothing unknown: {line}")
    flags = {}
    for name, default in _FLAGS.items():
        value = given.get(name, "yes" if default else "no")
        if value not in _YES_NO:
            raise MasterError(f"line {number}: {name} must be yes or no")
        flags[name] = _YES_NO[value]
    labels = [x.strip() for x in given.get("labels", "").split(",") if x.strip()]
    return Read(given["section"], given["title"], number, labels, flags)


def read_master(path: Path) -> list[Read]:
    data = path.read_bytes()
    lines = docx_lines(data) if path.suffix == ".docx" else data.decode("utf-8").splitlines()
    found: list[Read] = []
    places: dict[str, int] = {}
    for number, raw in enumerate(lines, start=1):
        line = raw.strip().replace("“", '"').replace("”", '"') if "[[clause" in raw else raw
        if line.startswith("[[clause") and line.endswith("]]"):
            clause = _marker(line, number)
            places[clause.section] = places.get(clause.section, 0) + GAP
            clause.sort_order = places[clause.section]
            found.append(clause)
        elif found:
            found[-1].lines.append(raw.rstrip())
        elif raw.strip() and not raw.startswith("#"):
            raise MasterError(f"line {number}: text before the first [[clause ...]]: {raw[:80]}")
    return found


def check_master(division: str, fmt: str, clauses: list[Read]) -> list[str]:
    known = format_of(division, fmt)
    if known is None:
        return [f"unknown division or format: {division} {fmt}"]
    out = [] if clauses else ["the file has no [[clause ...]] lines"]
    for c in clauses:
        problems = clause_problems(
            division, known, section=c.section, text=c.text, locked=c.flags["locked"],
            match_all=c.flags["match_all"], labels=c.labels,
        )  # fmt: skip
        if not c.text.strip():
            problems.append("it has no text")
        out += [f"line {c.line}, {c.title}: {p}" for p in problems]
    return out


async def import_master(
    session: AsyncSession, division: str, fmt: str, clauses: list[Read], *, overwrite: bool = False
) -> Report:
    """Create or update the clauses (the caller commits). Nothing is written if one is wrong."""
    if problems := check_master(division, fmt, clauses):
        raise MasterError("\n".join(problems))
    rows = await session.scalars(
        select(Clause).where(Clause.division == division, Clause.format == fmt)
    )
    existing = {(c.section, c.sort_order): c for c in rows}
    report = Report()
    for item in clauses:
        clause = existing.pop((item.section, item.sort_order), None)
        values = {"title": item.title, "text": item.text, **item.flags}
        if clause is None:
            clause = Clause(
                id=uuid.uuid4(), division=division, format=fmt, section=item.section,
                sort_order=item.sort_order, **values,
                labels=[ClauseLabel(work_type=k) for k in sorted(item.labels)],
            )  # fmt: skip
            session.add(clause)
            record_audit(
                session, action="clause.created", entity_type="clause", entity_id=clause.id,
                after={"division": division, "format": fmt, **snapshot(clause)},
            )  # fmt: skip
            report.created += 1
            continue
        same = {**snapshot(clause), **values, "labels": sorted(item.labels)} == snapshot(clause)
        if same:
            report.unchanged += 1
        elif clause.updated_by_id is not None and not overwrite:
            report.kept.append(f"{clause.section} {clause.sort_order}: {clause.title}")
        else:
            apply_changes(session, clause, values, item.labels, None)
            report.updated += 1
    report.not_in_file = [
        f"{c.section} {c.sort_order}: {c.title}" for c in existing.values() if c.active
    ]
    return report
