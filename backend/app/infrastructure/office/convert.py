"""Word -> PDF with LibreOffice, as a separate program for each document.

Every run gets its own temporary folder and LibreOffice profile: two runs sharing a profile
wait for each other or fail.
"""

import logging
import shutil
import subprocess
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

from app.core.config import get_settings
from app.core.problems import TooLarge, Unavailable, UnsupportedFile

log = logging.getLogger(__name__)
WINDOWS = Path("C:/Program Files/LibreOffice/program/soffice.exe")


def _soffice() -> str:
    configured = get_settings().soffice_path
    found = shutil.which(configured or "soffice")
    if found is None and not configured and WINDOWS.is_file():
        found = str(WINDOWS)
    if found is None:
        raise Unavailable(
            "The PDF can't be made: LibreOffice is not installed on the server. Install it, or "
            "set SOFFICE_PATH."
        )
    return found


MOST_UNPACKED = 200 * 1024 * 1024


def only_text(docx: bytes) -> None:
    """Refuse an uploaded file LibreOffice should not open: not a .docx, one that unpacks to a
    huge size, or one that would fetch something from outside (a linked picture or template)."""
    try:
        with zipfile.ZipFile(BytesIO(docx)) as packed:
            if sum(f.file_size for f in packed.infolist()) > MOST_UNPACKED:
                raise TooLarge("The Word file is too large when unpacked")
            if "word/document.xml" not in packed.namelist():
                raise UnsupportedFile("Send a Word file (.docx)")
            for name in (n for n in packed.namelist() if n.endswith(".rels")):
                content = packed.read(name)
                if b"<!DOCTYPE" in content or b"<!ENTITY" in content:
                    raise UnsupportedFile("This Word file can't be read")
                for link in ElementTree.fromstring(content):
                    kind = link.get("Type", "").rsplit("/", 1)[-1]
                    if link.get("TargetMode") == "External" and kind != "hyperlink":
                        raise UnsupportedFile(
                            f"The Word file has a linked {kind}: put it into the file itself"
                        )
    except (zipfile.BadZipFile, ElementTree.ParseError):
        raise UnsupportedFile("Send a Word file (.docx)") from None


def to_pdf(docx: bytes) -> bytes:
    program, timeout = _soffice(), get_settings().pdf_convert_timeout
    with tempfile.TemporaryDirectory(prefix="docx_pdf_", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        source = folder / "document.docx"
        source.write_bytes(docx)
        command = [
            program, f"-env:UserInstallation={(folder / 'profile').as_uri()}", "--headless",
            "--norestore", "--convert-to", "pdf", "--outdir", str(folder), str(source),
        ]  # fmt: skip
        try:
            done = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise Unavailable(
                f"Making the PDF took longer than {timeout:g} seconds; please try again"
            ) from None
        made = folder / "document.pdf"
        if not made.is_file():  # LibreOffice reports success even when it wrote nothing
            log.error("soffice made no PDF: %s %s", done.returncode, done.stderr[-500:])
            raise Unavailable("The PDF could not be made; please try again")
        return made.read_bytes()
