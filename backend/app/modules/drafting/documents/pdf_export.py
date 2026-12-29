"""The finished Word document as a PDF, and what is on its pages."""

import re
from dataclasses import dataclass

from app.infrastructure.office.convert import to_pdf
from app.modules.drafting.documents.pdf_fill import pdf_text

_MARK = re.compile(r"@@([A-Za-z0-9_-]+)@@")

__all__ = ["Layout", "mark", "measure", "to_pdf"]


@dataclass(frozen=True)
class Layout:
    """Where the sections of a DTP are: known only once its pages have been laid out."""

    pages: int
    starts: dict[str, int]  # section key -> its first page, from 1

    def ends(self) -> dict[str, int]:
        """The last page of each section: the page before the next one starts."""
        ordered = sorted(self.starts.items(), key=lambda s: s[1])
        after = [start for _, start in ordered[1:]] + [self.pages + 1]
        return {
            key: max(start, following - 1)
            for (key, start), following in zip(ordered, after, strict=True)
        }


def mark(section: str) -> str:
    """Printed very small, in white, where a section starts, in the copy that is measured."""
    return f"@@{section}@@"


def measure(pdf: bytes) -> Layout:
    starts: dict[str, int] = {}
    pages = pdf_text(pdf)
    for number, text in enumerate(pages, start=1):
        for key in _MARK.findall(re.sub(r"\s+", "", text)):
            starts.setdefault(key, number)
    return Layout(len(pages), starts)
