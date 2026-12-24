"""Write a tender's values into the NIC BOQ workbook (.xls) without disturbing it.

Mahatenders only accepts its own BOQ workbook: macros, hidden columns, locked cells and a
version stamp ("BoQ_Ver4.0") must stay exactly as issued. Opening and re-saving it with a
spreadsheet library would rebuild the file and drop the macros. So we don't rebuild anything:

  * The approved blank holds a placeholder in each cell we fill: a run of spaces of fixed
    length ("Name of Work: " + 296 spaces) or a number (0).
  * We find those exact bytes inside the file and overwrite them with the value, padded with
    spaces to the same length. A number is overwritten in its own 8 (or 4) bytes.
  * The file's size and every other byte stay the same. Afterwards we read the workbook back
    and check each value is where it belongs.

Excel's old .xls format (BIFF8) is a list of records: 2 bytes type, 2 bytes length, data.
"""

import io
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import olefile
import xlrd

SST, CONTINUE, LABELSST, NUMBER, RK, BOF, EOF = (
    0x00FC,
    0x003C,
    0x00FD,
    0x0203,
    0x027E,
    0x0809,
    0x000A,
)


class XlsFillError(ValueError):
    def __init__(self, field: str | None, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass
class _String:
    length: int  # characters
    wide: bool  # stored as 2 bytes per character
    segments: list[tuple[int, int]]  # (offset in stream, characters) — split by CONTINUE


def _records(stream: bytes) -> list[tuple[int, int, int]]:
    """(type, offset of data, length) of every record, in order."""
    out, pos = [], 0
    while pos + 4 <= len(stream):
        kind, size = struct.unpack_from("<HH", stream, pos)
        out.append((kind, pos + 4, size))
        pos += 4 + size
    return out


def _strings(stream: bytes, records: list[tuple[int, int, int]]) -> list[_String]:
    """Locate every shared string's characters inside the stream (globals SST + CONTINUEs)."""
    index = next(i for i, r in enumerate(records) if r[0] == SST)
    chunks = [records[index]]
    for record in records[index + 1 :]:
        if record[0] != CONTINUE:
            break
        chunks.append(record)

    chunk, pos = 0, chunks[0][1] + 8  # skip total + unique counts
    end = chunks[0][1] + chunks[0][2]
    unique = struct.unpack_from("<I", stream, chunks[0][1] + 4)[0]

    def advance_if_needed() -> None:
        nonlocal chunk, pos, end
        if pos >= end and chunk + 1 < len(chunks):
            chunk += 1
            pos, end = chunks[chunk][1], chunks[chunk][1] + chunks[chunk][2]

    def skip(count: int) -> None:  # bytes that never split across records mid-way here
        nonlocal pos
        while count:
            advance_if_needed()
            step = min(count, end - pos)
            pos += step
            count -= step

    found: list[_String] = []
    for _ in range(unique):
        advance_if_needed()
        length, flags = struct.unpack_from("<HB", stream, pos)
        pos += 3
        rich = struct.unpack_from("<H", stream, pos)[0] if flags & 0x08 else 0
        pos += 2 if flags & 0x08 else 0
        ext = struct.unpack_from("<I", stream, pos)[0] if flags & 0x04 else 0
        pos += 4 if flags & 0x04 else 0
        wide = bool(flags & 0x01)
        first_wide = wide
        segments: list[tuple[int, int]] = []
        left = length
        while left:
            advance_if_needed()
            if segments:  # a string continued in the next record restates its width
                wide = bool(stream[pos] & 0x01)
                pos += 1
            fits = (end - pos) // (2 if wide else 1)
            take = min(left, fits)
            if wide != first_wide:
                segments.append((-1, take))  # mixed widths: we refuse to touch this string
            else:
                segments.append((pos, take))
            pos += take * (2 if wide else 1)
            left -= take
        found.append(_String(length, first_wide, segments))
        skip(4 * rich + ext)
    return found


def _first_sheet_cells(
    stream: bytes, records: list[tuple[int, int, int]]
) -> dict[tuple[int, int], tuple[int, int]]:
    """(row, col) -> (record type, data offset) for the first worksheet."""
    bofs = [i for i, r in enumerate(records) if r[0] == BOF]
    start = bofs[1]  # bofs[0] is the workbook globals
    cells: dict[tuple[int, int], tuple[int, int]] = {}
    for kind, offset, _ in records[start + 1 :]:
        if kind == EOF:
            break
        if kind in (LABELSST, NUMBER, RK):
            row, col = struct.unpack_from("<HH", stream, offset)
            cells[(row, col)] = (kind, offset)
    return cells


def _all_sst_uses(stream: bytes, records: list[tuple[int, int, int]]) -> dict[int, int]:
    uses: dict[int, int] = {}
    for kind, offset, _ in records:
        if kind == LABELSST:
            isst = struct.unpack_from("<I", stream, offset + 6)[0]
            uses[isst] = uses.get(isst, 0) + 1
    return uses


def _rk(value: float) -> int | None:
    """Excel's compact number form, if the value fits it exactly (else None)."""
    for scaled, flag in ((value, 0), (value * 100, 1)):
        if float(scaled).is_integer() and -(2**29) <= scaled < 2**29:
            return (int(scaled) << 2) | 0x02 | flag
    return None


def fill_xls(
    blank: bytes, cells: list[dict[str, Any]], tokens: dict[str, str]
) -> tuple[bytes, list[dict[str, Any]]]:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "boq.xls"
        path.write_bytes(blank)
        with olefile.OleFileIO(str(path), write_mode=True) as ole:
            stream = bytearray(ole.openstream("Workbook").read())
            records = _records(bytes(stream))
            strings = _strings(bytes(stream), records)
            sheet = _first_sheet_cells(bytes(stream), records)
            uses = _all_sst_uses(bytes(stream), records)
            targets: dict[int, list[tuple[int, int]]] = {}
            inserted: list[dict[str, Any]] = []

            for spec in cells:
                row, col = spec["cell"]
                field = spec.get("field")
                kind, offset = sheet.get((row, col), (None, 0))
                if "number" in spec:
                    value = float(str(spec["number"]).format(**tokens))
                    if kind == NUMBER:
                        struct.pack_into("<d", stream, offset + 6, value)
                    elif kind == RK and (rk := _rk(value)) is not None:
                        struct.pack_into("<I", stream, offset + 6, rk)
                    else:
                        raise XlsFillError(field, f"BOQ cell {row},{col} can't hold {value}")
                    inserted.append(
                        {
                            "field": field,
                            "cell": [row, col],
                            "text": f"{value:.2f}".removesuffix(".00"),
                        }
                    )
                    continue

                if kind != LABELSST:
                    raise XlsFillError(field, f"BOQ cell {row},{col} is not a text placeholder")
                isst = struct.unpack_from("<I", stream, offset + 6)[0]
                targets.setdefault(isst, []).append((row, col))
                string = strings[isst]
                text = str(spec["text"]).format(**tokens).rstrip()
                if len(text) > string.length:
                    raise XlsFillError(
                        field,
                        f"Too long for the BOQ: {len(text)} characters, room for {string.length}",
                    )
                if any(seg_offset < 0 for seg_offset, _ in string.segments):
                    raise XlsFillError(field, f"BOQ cell {row},{col}: placeholder can't be edited")
                padded = text.ljust(string.length)
                try:
                    data = padded.encode("utf-16-le" if string.wide else "latin-1")
                except UnicodeEncodeError:
                    raise XlsFillError(
                        field, "The BOQ can only hold English letters here"
                    ) from None
                width = 2 if string.wide else 1
                done = 0
                for seg_offset, count in string.segments:
                    stream[seg_offset : seg_offset + count * width] = data[
                        done : done + count * width
                    ]
                    done += count * width
                inserted.append({"field": field, "cell": [row, col], "text": text})

            # A placeholder shared with a cell we were not told to fill would change that cell too.
            for isst, cells_here in targets.items():
                if uses.get(isst, 0) != len(cells_here):
                    raise XlsFillError(
                        None, f"BOQ placeholder {cells_here} is shared with other cells"
                    )
            ole.write_stream("Workbook", bytes(stream))
        result = path.read_bytes()
    return result, inserted


def read_cells(data: bytes, cells: list[tuple[int, int]]) -> dict[tuple[int, int], Any]:
    """Values of the first sheet's cells, read back with an independent reader (xlrd)."""
    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    return {(r, c): sheet.cell_value(r, c) for r, c in cells}


def has_macros(data: bytes) -> bool:
    with olefile.OleFileIO(io.BytesIO(data)) as ole:
        return bool(ole.exists("_VBA_PROJECT_CUR/VBA"))
