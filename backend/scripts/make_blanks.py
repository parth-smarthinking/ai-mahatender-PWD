"""Make a template's blank documents from one real tender of that division (run by hand).

    python scripts/make_blanks.py <template folder> <folder of downloaded tenders>

The template folder's source.yaml says which tender the blanks come from and what is taken out:

    dtp: <tender folder>/<DTP file>     boq: <tender folder>/<BOQ file>
    remove: {page: [[x0, x1, y0, y1], ...]}   text objects starting (x, baseline y) in a box
    estimate_pages: [first, last]       the old estimate's own pages (Schedule B, specs)
    boq_text: {"row,col": "placeholder start"}   cells that become space-padded placeholders
    boq_zero: ["row,col"]                        numbers that become 0

DTP: the old tender's text is removed where the form's values are written into blank space,
and its estimate pages are taken out: the officer's items are drawn there. Figures inside
running sentences stay; the template "replaces" them.

BOQ: placeholders as above. The totals are formulas: their saved results are cleared to
0 / spaces and the formulas marked "always recalculate", so Excel works them out again.
"""

import io
import struct
import sys
from pathlib import Path
from typing import Any

import olefile
import pypdfium2 as pdfium
import pypdfium2.raw as raw
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.drafting.documents.pdf_fill import _drop_ops
from app.modules.drafting.documents.xls_fill import (
    BOF,
    EOF,
    LABELSST,
    NUMBER,
    RK,
    _records,
    _strings,
)


def blank_dtp(source: bytes, remove: dict[int, list[list[float]]], estimate: list[int]) -> bytes:
    """Old text removed by dropping its drawing commands (pdfium never rewrites a page:
    that can merge two fonts of the page into one), then the estimate pages taken out."""
    pdf = pdfium.PdfDocument(source)
    dropped: dict[int, set[int]] = {}
    for number, boxes in remove.items():
        texts = [
            o for o in pdf[number - 1].get_objects(max_depth=1) if o.type == raw.FPDF_PAGEOBJ_TEXT
        ]
        dropped[number] = {
            i
            for i, obj in enumerate(texts)
            if any(
                x0 <= obj.get_bounds()[0] <= x1 and y0 <= obj.get_matrix().get()[5] <= y1
                for x0, x1, y0, y1 in boxes
            )
        }
    pdf.close()
    cleaned = _drop_ops(source, source, {n: v for n, v in dropped.items() if v})

    pdf = pdfium.PdfDocument(cleaned)
    for number in reversed(range(estimate[0], estimate[1] + 1)):
        pdf.del_page(number - 1)
    out = io.BytesIO()
    pdf.save(out)
    pdf.close()
    return out.getvalue()


FORMULA, STRING = 0x0006, 0x0207


def blank_boq(
    source: bytes, texts: dict[tuple[int, int], str], zeros: set[tuple[int, int]]
) -> bytes:
    ole = olefile.OleFileIO(source)
    stream = bytearray(ole.openstream("Workbook").read())
    records = _records(bytes(stream))
    strings = _strings(bytes(stream), records)
    start = [i for i, r in enumerate(records) if r[0] == BOF][1]
    sheet = records[start + 1 :]
    placeholders = texts
    for i, (kind, offset, _size) in enumerate(sheet):
        if kind == EOF:
            break
        row, col = struct.unpack_from("<HH", stream, offset)
        if kind == LABELSST and (row, col) in placeholders:
            string = strings[struct.unpack_from("<I", stream, offset + 6)[0]]
            text = (
                placeholders[(row, col)]
                .ljust(string.length)
                .encode("utf-16-le" if string.wide else "latin-1")
            )
            width, done = (2 if string.wide else 1), 0
            for seg, count in string.segments:
                stream[seg : seg + count * width] = text[done : done + count * width]
                done += count * width
        elif (row, col) in zeros and kind == NUMBER:
            struct.pack_into("<d", stream, offset + 6, 0.0)
        elif (row, col) in zeros and kind == RK:
            struct.pack_into("<I", stream, offset + 6, 0x02)
        elif kind == FORMULA and 12 <= row <= 15 and col >= 52:
            result = bytes(stream[offset + 6 : offset + 14])
            if result[6:8] == b"\xff\xff" and result[0] == 0:  # text result: next STRING
                kind2, off2, _ = sheet[i + 1]
                assert kind2 == STRING, (row, col)
                count, flags = struct.unpack_from("<HB", stream, off2)
                width = 2 if flags & 1 else 1
                stream[off2 + 3 : off2 + 3 + count * width] = (" " * count).encode(
                    "utf-16-le" if width == 2 else "latin-1"
                )
            elif result[6:8] != b"\xff\xff":  # a number
                struct.pack_into("<d", stream, offset + 6, 0.0)
            grbit = struct.unpack_from("<H", stream, offset + 14)[0]
            struct.pack_into("<H", stream, offset + 14, grbit | 0x0001)  # always recalculate
    ole.close()
    out = io.BytesIO(source)
    with olefile.OleFileIO(out, write_mode=True) as writable:
        writable.write_stream("Workbook", bytes(stream))
    return out.getvalue()


def _cell(key: str) -> tuple[int, int]:
    row, col = key.split(",")
    return int(row), int(col)


if __name__ == "__main__":
    folder, downloads = Path(sys.argv[1]), Path(sys.argv[2])
    spec: dict[str, Any] = yaml.safe_load((folder / "source.yaml").read_text())
    dtp = blank_dtp(
        (downloads / spec["dtp"]).read_bytes(),
        {int(k): v for k, v in spec["remove"].items()},
        spec["estimate_pages"],
    )
    (folder / "dtp.pdf").write_bytes(dtp)
    boq = blank_boq(
        (downloads / spec["boq"]).read_bytes(),
        {_cell(k): v for k, v in spec["boq_text"].items()},
        {_cell(k) for k in spec.get("boq_zero", [])},
    )
    (folder / "boq.xls").write_bytes(boq)
    print("wrote", folder / "dtp.pdf", folder / "boq.xls")
