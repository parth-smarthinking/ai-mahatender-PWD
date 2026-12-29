"""Import the cleaned master of a division's DTP format into the clauses table (run by hand).

    python scripts/import_clauses.py south_mumbai A <path to clauses_A.txt>
    ... --check        only look for mistakes; needs no database
    ... --overwrite    also replace clauses that were changed in the app since

The file format is described in app/modules/clauses/importing.py. It is safe to run again.
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import dispose_engine, get_session_factory
from app.modules.clauses.importing import MasterError, check_master, import_master, read_master


async def main(args: argparse.Namespace) -> None:
    clauses = read_master(args.file)
    if problems := check_master(args.division, args.format, clauses):
        raise MasterError("\n".join(problems))
    print(f"{len(clauses)} clauses read, no mistakes")
    if args.check:
        return
    async with get_session_factory()() as session:
        report = await import_master(
            session, args.division, args.format, clauses, overwrite=args.overwrite
        )
        await session.commit()
    await dispose_engine()
    print(f"{report.created} added, {report.updated} updated, {report.unchanged} unchanged")
    for text, names in (
        ("Changed in the app, so left as they are (--overwrite replaces them)", report.kept),
        ("Not in the file but still printed; switch them off in the app", report.not_in_file),
    ):
        if names:
            print(f"{text}:", *names, sep="\n  ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("division")
    parser.add_argument("format")
    parser.add_argument("file", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    try:
        asyncio.run(main(parser.parse_args()))
    except MasterError as exc:
        sys.exit(f"Not imported:\n{exc}")
