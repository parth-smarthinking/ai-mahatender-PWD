"""What a clause must be like before it may be printed in a tender."""

from app.modules.drafting.documents.division import (
    DtpFormat,
    list_work_types,
    load_division,
    load_format,
)
from app.modules.drafting.documents.markup import PAGE_OF, PAGES, TABLES, blanks, problems
from app.modules.drafting.documents.template import field_defs
from app.modules.drafting.documents.values import setup_blanks

MANPOWER = "manpower"  # also the label for any kind of work that brings workers


def format_of(division: str, fmt: str) -> DtpFormat | None:
    return load_format(division, fmt) if load_division(division) else None


def allowed_blanks(division: str, fmt: DtpFormat, labels: list[str], match_all: bool) -> set[str]:
    """The {blanks} that always have a value where the clause is printed: those of the format's
    own form, and those of the labelled kinds of work (with "any of them", what all have)."""
    names = setup_blanks(field_defs(fmt.fields))
    names |= {*TABLES, PAGES, *(f"{PAGE_OF}{s.key}" for s in fmt.sections)}
    own = [setup_blanks(field_defs(w.fields)) for w in list_work_types(division) if w.key in labels]
    if own:
        names |= set.union(*own) if match_all else set.intersection(*own)
    return names


def clause_problems(
    division: str, fmt: DtpFormat, *, section: str, text: str, locked: bool, match_all: bool,
    labels: list[str],
) -> list[str]:  # fmt: skip
    out = []
    if fmt.section(section) is None:
        known = ", ".join(s.key for s in fmt.sections)
        out.append(f"unknown section '{section}' (this format has: {known})")
    kinds = {w.key for w in list_work_types(division)} | {MANPOWER}
    if unknown := sorted(set(labels) - kinds):
        out.append(f"unknown label: {', '.join(unknown)}")
    if len(labels) != len(set(labels)):
        out.append("a label is given twice")
    if match_all and len(labels) < 2:
        out.append("'all labels' needs at least two labels")
    out += [f"the text has {p}" for p in problems(text)]
    used = blanks(text)
    if locked and used:
        out.append(f"a locked clause can't have blanks: {', '.join(sorted(set(used)))}")
    if missing := sorted(set(used) - allowed_blanks(division, fmt, labels, match_all)):
        out.append(f"no field of the form fills: {', '.join(missing)}")
    return out
