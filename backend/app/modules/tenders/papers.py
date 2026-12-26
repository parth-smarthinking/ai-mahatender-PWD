"""Upload tender: checking and reading the papers a tender is made from.

The officer adds files without sorting them: a notice, a DTP and a BOQ, or one PDF with all of
them. Here each file is checked, what it contains is found, and the tender's details are read
from the text (app/modules/tenders/paper_facts.py, no AI). Nothing is saved.
"""

import logging
import re
from dataclasses import dataclass, field

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.problems import Invalid
from app.modules.documents.validation import (
    PDF,
    XLS,
    XLSX,
    CheckedUpload,
    UploadRejected,
    check_upload,
)
from app.modules.tenders.paper_facts import (
    FIRST_PAGES,
    KINDS,
    PaperFacts,
    PaperPage,
    is_notice_page,
    likely_kinds,
    paper_kinds,
    read_paper_facts,
)
from app.pipelines.boq import excel_text
from app.pipelines.page_rows import page_rows
from app.pipelines.pages import MIN_TEXT_CHARS, page_texts

log = logging.getLogger(__name__)

MAX_FILES = 10
MAX_PAGES = 400  # text only: about 5 ms a page
MAX_ROW_PAGES = 15  # pages read row by row as well: the notice, and others with its table
_TABLE = re.compile(r"earnest money|submission (?:period|date|end)", re.I)


@dataclass
class Paper:
    upload: UploadFile
    checked: CheckedUpload
    name: str
    position: int  # among the files as they were sent
    kinds: list[str] = field(default_factory=list)  # of KINDS
    kinds_found: bool = True  # False: nothing in the file says it, so the usual is taken
    page_count: int | None = None  # None: Excel, or it could not be opened
    scanned_pages: int = 0  # pages with no text: nothing can be read from them
    readable: bool = True  # False: locked or broken
    pages: list[PaperPage] = field(default_factory=list)


@dataclass
class ReadPapers:
    facts: PaperFacts
    pages: list[PaperPage]  # the notice's before the DTP's and the BOQ's

    @property
    def words(self) -> str:
        """All the text of the PDFs (for the region)."""
        return "\n".join(p.text for p in self.pages if p.number is not None)

    @property
    def first_pages(self) -> list[str]:
        """The text the AI may be asked about, if a detail was not found."""
        return [p.text for p in self.pages if p.number is not None and p.number <= FIRST_PAGES]


def _bad(message: str) -> Invalid:
    return Invalid(message)


def check_papers(files: list[UploadFile]) -> list[Paper]:
    """Every file checked (PDF or Excel, size); the same file added twice is kept once."""
    if not any(f.filename for f in files):
        raise _bad("Add at least one file: the notice, DTP or BOQ")
    if len(files) > MAX_FILES:
        raise _bad(f"Add at most {MAX_FILES} files")
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    papers: dict[str, Paper] = {}
    for position, file in enumerate(files):
        if not (name := file.filename or ""):
            continue
        try:
            checked = check_upload(file.file, name, max_bytes, allow_legacy_boq=True)
        except UploadRejected as exc:
            raise _bad(f"{name}: {exc}") from None
        if checked.kind not in (PDF, XLS, XLSX):
            raise _bad(f"{name}: send a PDF or Excel file")
        papers.setdefault(checked.sha256, Paper(file, checked, name, position))
    return list(papers.values())


def _read(paper: Paper) -> None:
    stream = paper.upload.file
    try:
        stream.seek(0)
        data = stream.read()
        if paper.checked.kind != PDF:
            paper.kinds = ["boq"]
            paper.pages = [PaperPage(paper.name, None, excel_text(data))]
            return
        texts = page_texts(data, 1, MAX_PAGES)
        paper.page_count = len(texts)
        paper.scanned_pages = sum(len(t) < MIN_TEXT_CHARS for t in texts.values())
        paper.kinds = paper_kinds(paper.name, list(texts.values()))
        tables = [n for n, t in texts.items() if is_notice_page(" ".join(t.split()))]
        tables += [n for n, t in texts.items() if n not in tables and _TABLE.search(t)]
        rows = page_rows(data, tables[:MAX_ROW_PAGES])
        paper.pages = [PaperPage(paper.name, n, t, rows.get(n, "")) for n, t in texts.items()]
    except Exception:  # a locked or broken file: the officer types the details
        log.exception("could not read a tender paper")
        paper.readable = False
        if paper.checked.kind == PDF:
            paper.kinds = paper.kinds or paper_kinds(paper.name, [])
    finally:
        stream.seek(0)  # stored next, from the start
        if not paper.kinds:
            paper.kinds, paper.kinds_found = likely_kinds(paper.page_count), False


def read_papers(papers: list[Paper]) -> ReadPapers:
    """Fills in each paper's kinds and pages, and reads the tender's details from them."""
    for paper in papers:
        _read(paper)
    in_order = sorted(papers, key=lambda paper: KINDS.index(paper.kinds[0]))
    pages = [page for paper in in_order for page in paper.pages]
    return ReadPapers(read_paper_facts(pages), pages)


def set_kinds(papers: list[Paper], files: list[UploadFile], kinds: list[str]) -> None:
    """The officer's own answer to what each file contains ("notice,dtp"), one per file."""
    if len(kinds) != len(files):
        raise _bad("Give the contents of every file")
    chosen = {id(file): value for file, value in zip(files, kinds, strict=True)}
    for paper in papers:
        wanted = {k.strip() for k in chosen[id(paper.upload)].split(",") if k.strip()}
        if not wanted:
            raise _bad(f"{paper.name}: say what this file contains (notice, DTP or BOQ)")
        if not wanted <= set(KINDS):
            raise _bad(f"{paper.name}: unknown contents")
        if paper.checked.kind != PDF and wanted != {"boq"}:
            raise _bad(f"{paper.name}: the notice and DTP must be PDFs")
        paper.kinds = [k for k in KINDS if k in wanted]


def document_types(papers: list[Paper]) -> list[str]:
    """The one document type each file is stored under. A PDF with the notice and the DTP is
    stored once, as the notice (some checklist values are read only from one, and both types
    are read for the checklist); if the notice also came as its own file, the big PDF is the
    DTP."""
    own_notice = any(p.kinds == ["notice"] for p in papers)
    types = []
    for paper in papers:
        if "notice" in paper.kinds and not (own_notice and "dtp" in paper.kinds):
            types.append("nit")
        else:
            types.append("dtp" if "dtp" in paper.kinds else "boq")
    return types
