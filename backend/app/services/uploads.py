"""Checking an uploaded file before we keep it.

We never trust the file name or the type the browser claims: anyone can rename `virus.exe`
to `licence.pdf`. Instead we look at the file's first bytes ("magic numbers"), which every
real file format starts with.
"""

import hashlib
import zipfile
from dataclasses import dataclass
from typing import IO

CHUNK = 1024 * 1024


@dataclass(frozen=True)
class FileKind:
    content_type: str
    extension: str


PDF = FileKind("application/pdf", ".pdf")
XLSX = FileKind("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", ".xlsx")
XLS = FileKind("application/vnd.ms-excel", ".xls")
JPEG = FileKind("image/jpeg", ".jpg")
PNG = FileKind("image/png", ".png")


class UploadRejected(ValueError):
    """The file is too big, empty, or not a type we accept. The message is user-facing."""


@dataclass(frozen=True)
class CheckedUpload:
    kind: FileKind
    size_bytes: int
    sha256: str


def sniff(head: bytes, filename: str, *, allow_legacy_boq: bool = False) -> FileKind:
    if head.startswith(b"%PDF-"):
        return PDF
    # .xlsx files are ZIP archives; so are .docx and others, hence the extra name check
    if head.startswith(b"PK\x03\x04") and filename.lower().endswith(".xlsx"):
        return XLSX
    if (
        allow_legacy_boq
        and filename.lower().endswith(".xls")
        and head.startswith(bytes.fromhex("D0CF11E0A1B11AE1"))
    ):
        return XLS
    if head.startswith(b"\xff\xd8\xff"):
        return JPEG
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    raise UploadRejected("Only PDF, Excel (.xlsx), JPEG and PNG files are accepted")


def _is_workbook(fileobj: IO[bytes]) -> bool:
    """Any ZIP can be named .xlsx; a real one holds a workbook."""
    fileobj.seek(0)
    try:
        with zipfile.ZipFile(fileobj) as archive:
            return "xl/workbook.xml" in archive.namelist()
    except (zipfile.BadZipFile, ValueError, OSError):
        return False


def check_upload(
    fileobj: IO[bytes],
    filename: str,
    max_bytes: int,
    *,
    allow_legacy_boq: bool = False,
) -> CheckedUpload:
    """Reads the file once: detects its type, counts its size, and fingerprints it (SHA-256).
    Leaves the file positioned at the start, ready to be stored."""
    digest = hashlib.sha256()
    size = 0
    kind: FileKind | None = None
    fileobj.seek(0)
    while chunk := fileobj.read(CHUNK):
        if kind is None:
            kind = sniff(chunk[:16], filename, allow_legacy_boq=allow_legacy_boq)
        size += len(chunk)
        if size > max_bytes:
            raise UploadRejected(f"File is larger than {max_bytes // (1024 * 1024)} MB")
        digest.update(chunk)
    if kind is None:
        raise UploadRejected("File is empty")
    if kind is XLSX and not _is_workbook(fileobj):
        raise UploadRejected("This is not an Excel file, or it is damaged")
    fileobj.seek(0)
    return CheckedUpload(kind=kind, size_bytes=size, sha256=digest.hexdigest())
