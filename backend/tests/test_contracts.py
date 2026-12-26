"""What others rely on: the API's shapes, and what waits in the database and the queue.

`contracts/api.json` is the API without its texts. Something new may be added; what is there
may not change or go, because the frontend is released on its own. After an addition, or a
change that the frontend agreed to:

    UPDATE_API_CONTRACT=1 pytest tests/test_contracts.py
    $env:UPDATE_API_CONTRACT=1; pytest tests/test_contracts.py      (PowerShell)
"""

import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.core import problems
from app.core.errors import STATUS
from app.infrastructure.queue.celery_app import JOB_TASK_NAME
from app.workers.registry import KINDS

SAVED = Path(__file__).parent / "contracts" / "api.json"
TEXTS = {"description", "summary", "title"}


def shapes(node: Any, *, names: bool = False) -> Any:
    """Without the texts. `names`: the keys are a schema's own field names, not keywords."""
    if isinstance(node, dict):
        return {
            key: shapes(value, names=key == "properties" and not names)
            for key, value in sorted(node.items())
            if names or key not in TEXTS or not isinstance(value, str)
        }
    return [shapes(item) for item in node] if isinstance(node, list) else node


def changes(old: Any, new: Any, where: str = "") -> list[str]:
    """What is gone or different. More keys in a dict are additions, so they are fine."""
    if isinstance(old, dict) and isinstance(new, dict):
        gone = [f"gone: {where}/{key}" for key in old if key not in new]
        return gone + [
            line
            for key in old
            if key in new
            for line in changes(old[key], new[key], f"{where}/{key}")
        ]
    return [] if old == new else [f"changed: {where}: {old} -> {new}"]


def test_the_api_only_grows(app: FastAPI) -> None:
    api = app.openapi()
    now = shapes({"paths": api["paths"], "schemas": api["components"]["schemas"]})
    if os.environ.get("UPDATE_API_CONTRACT"):
        SAVED.parent.mkdir(exist_ok=True)
        SAVED.write_text(json.dumps(now, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    saved = json.loads(SAVED.read_text(encoding="utf-8"))
    assert changes(saved, now) == []
    assert set(now["paths"]) == set(saved["paths"]), "new endpoints: update the contract"


def test_a_change_is_noticed() -> None:
    old = {"a": {"type": "string"}, "b": [1]}
    assert changes(old, {**old, "c": 1}) == []
    assert changes(old, {"a": {"type": "integer"}, "b": [1]}) == [
        "changed: /a/type: string -> integer"
    ]
    assert changes(old, {"b": [1, 2]}) == ["gone: /a", "changed: /b: [1] -> [1, 2]"]
    field = {"properties": {"title": {"title": "Title", "type": "string"}}, "title": "X"}
    assert shapes(field) == {"properties": {"title": {"type": "string"}}}


def test_the_names_that_are_stored_stay() -> None:
    """In `jobs.kind`, and in messages that wait in Redis while a new version is installed."""
    assert JOB_TASK_NAME == "jobs.run"
    assert set(KINDS) == {
        "bid.check",
        "document.extract",
        "document.find_parts",
        "document.inspect",
        "document.page_words",
        "document.signatures",
        "shortfall.email",
        "tender.checklist_values",
        "tender.criteria_from_nit",
        "tender.requirements",
    }
    assert [name for name, kind in KINDS.items() if kind.once] == ["shortfall.email"]


@pytest.mark.parametrize(("problem", "status"), STATUS.items())
async def test_a_refusal_answers_like_before(
    app: FastAPI, client: httpx.AsyncClient, problem: type[problems.Problem], status: int
) -> None:
    detail = {"code": "no_cost", "message": "The estimated cost is missing"}

    @app.get("/refuse")
    async def refuse(words: bool) -> None:
        raise problem("In words" if words else detail)

    words = await client.get("/refuse?words=true")
    assert (words.status_code, words.json()) == (status, {"detail": "In words"})
    assert (await client.get("/refuse?words=false")).json() == {"detail": detail}


def test_every_kind_of_refusal_has_a_status() -> None:
    assert set(STATUS) == set(problems.Problem.__subclasses__())
