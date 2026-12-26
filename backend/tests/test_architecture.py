"""Which part of the app may use which. A new import in the wrong direction fails here."""

import ast
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
# Two features that use each other. Each pair is a debt: remove it when the reason goes, and
# don't add one to make a test pass.
KNOWN_PAIRS = {
    # A bidder's upload starts reading the tender notice for the checklist
    ("checklists", "documents"),
    # A tender is made from uploaded files; every upload takes the tender's lock first
    ("documents", "tenders"),
}
# Names the protocol and the job rows that a queue message is about
QUEUE_MAY_USE = {"modules.jobs", "workers"}


def imports() -> Iterator[tuple[str, str]]:
    """(module, module it imports), both without "app."."""
    files = {".".join(f.relative_to(APP).with_suffix("").parts): f for f in APP.rglob("*.py")}
    for name, path in files.items():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("app."):
                target = str(node.module).removeprefix("app.")
                for alias in node.names:
                    inside = f"{target}.{alias.name}"
                    yield name, inside if inside in files else target
            elif isinstance(node, ast.ImportFrom | ast.Import):
                outside = node.module if isinstance(node, ast.ImportFrom) else node.names[0].name
                yield name, f"<{outside}>"


ALL = sorted(set(imports()))


def within(name: str, *packages: str) -> bool:
    return any(name == p or name.startswith(f"{p}.") for p in packages)


def feature(name: str) -> str:
    return name.split(".")[1] if within(name, "modules") else ""


def wrong(source: tuple[str, ...], target: tuple[str, ...]) -> list[str]:
    return [f"{a} -> {b}" for a, b in ALL if within(a, *source) and within(b, *target)]


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (("core",), ("modules", "pipelines", "workers", "diagnostics", "criteria")),
        (("models",), ("modules", "pipelines", "workers", "services", "infrastructure")),
        (("criteria",), ("modules", "pipelines", "infrastructure", "workers")),
        (("pipelines",), ("modules", "workers", "services")),
        (("services",), ("modules", "pipelines", "workers", "infrastructure")),
        (("modules",), ("workers",)),  # a feature creates jobs; the worker finds the handler
        (
            ("core", "models", "criteria", "pipelines", "services", "modules", "infrastructure"),
            ("diagnostics", "main"),
        ),
    ],
)
def test_lower_parts_do_not_know_the_upper_ones(
    source: tuple[str, ...], target: tuple[str, ...]
) -> None:
    assert wrong(source, target) == []


def test_infrastructure_does_not_know_the_features() -> None:
    found = [
        line
        for line in wrong(("infrastructure",), ("modules", "pipelines", "workers", "services"))
        if not (
            line.startswith("infrastructure.queue.")
            and within(line.split(" -> ")[1], *QUEUE_MAY_USE)
        )
    ]
    assert found == []


def test_features_do_not_use_each_others_routers() -> None:
    assert [
        f"{a} -> {b}"
        for a, b in ALL
        if feature(b) and b.endswith("router") and not within(a, "main")
    ] == []


def test_only_known_features_use_each_other() -> None:
    uses = defaultdict(set)
    for a, b in ALL:
        if feature(a) and feature(b) and feature(a) != feature(b):
            uses[feature(a)].add(feature(b))
    reached: dict[str, set[str]] = {}
    for start in list(uses):
        seen: set[str] = set()
        todo = [start]
        while todo:
            for other in uses.get(todo.pop(), set()) - seen:
                seen.add(other)
                todo.append(other)
        reached[start] = seen
    circles = {(min(a, b), max(a, b)) for a in uses for b in uses[a] if a in uses.get(b, set())}
    assert circles == KNOWN_PAIRS
    in_a_circle = {a for a, seen in reached.items() if a in seen}
    assert in_a_circle == {name for pair in KNOWN_PAIRS for name in pair}


def test_http_is_spoken_only_at_the_edge() -> None:
    """Services raise app.core.problems; only routers and the login know status codes."""
    edge = {"main", "core.errors", "core.middleware", "core.health_router", "core.db"}
    edge |= {"modules.identity.dependencies", "infrastructure.queue.celery_queue"}
    takes_files = {"modules.tenders.papers", "modules.tenders.intake", "modules.documents.upload"}
    takes_files |= {f"modules.{m}.service" for m in ("documents", "drafting", "shortfalls")}
    takes_files |= {"modules.prechecks.service"}  # they take FastAPI's UploadFile, nothing else
    speaks = {a for a, b in ALL if b in ("<fastapi>", "<fastapi.responses>", "<starlette>")}
    speaks -= {a for a in speaks if a.endswith("router")}
    assert speaks - edge - takes_files == set()
    for name in takes_files:
        text = (APP / (name.replace(".", "/") + ".py")).read_text(encoding="utf-8")
        assert "from fastapi import UploadFile\n" in text and "HTTPException" not in text, name
