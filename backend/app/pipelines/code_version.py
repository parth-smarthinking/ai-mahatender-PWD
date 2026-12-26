"""Which version of the reading code made a saved AI reading.

A saved reading may be used again only if reading the file now would give the same. So its key
holds a fingerprint of the code: prompts, schemas, page rendering, the AI call. It is made from
what the code says, not from where it is: the paths of imports and the line endings are left
out, so moving a file, or another checkout, keeps every reading that was paid for. Any other
change to the files, even a comment, gives a new fingerprint. That is safe: it only costs
reading a file again.
"""

import ast
import hashlib
from collections.abc import Mapping
from functools import cache
from pathlib import Path

APP = Path(__file__).resolve().parents[1]


def canonical(source: str) -> str:
    """The code without the places it imports from: only the names it takes from our own
    modules, sorted. Everything after the imports is kept as it is."""
    source = source.replace("\r\n", "\n")
    lines = source.split("\n")
    imports = [n for n in ast.parse(source).body if isinstance(n, ast.Import | ast.ImportFrom)]
    names: list[str] = []
    dropped: set[int] = set()
    for node in imports:
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "app":
            names += [f"{n.name} as {n.asname or n.name}" for n in node.names]
            dropped.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    end = max((n.end_lineno or n.lineno for n in imports), default=0)
    head = [
        text
        for number, text in enumerate(lines[:end], start=1)
        if number not in dropped and text.strip()
    ]
    return "\n".join([*head, *sorted(names), *lines[end:]])


@cache
def _fingerprint(files: tuple[tuple[str, str], ...], extra: tuple[Path, ...]) -> str:
    digest = hashlib.sha256()
    for name, place in files:
        digest.update(name.encode())
        digest.update(canonical((APP / place).read_text(encoding="utf-8")).encode())
    for path in extra:
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def fingerprint(files: Mapping[str, str], *extra: Path, same_as: Mapping[str, str]) -> str:
    """`files`: a lasting name for each file -> where it is now (under app/).

    `same_as`: fingerprint now -> the one that saved readings were made with, for code that
    was changed without changing what it does. An entry stops counting by itself when the code
    changes; add one only after checking that the readings are the same."""
    now = _fingerprint(tuple(files.items()), extra)
    return same_as.get(now, now)
