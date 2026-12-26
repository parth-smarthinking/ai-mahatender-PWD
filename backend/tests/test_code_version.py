"""A saved AI reading outlives moving the code, and nothing else (app/pipelines/code_version.py)."""

from pathlib import Path

import pytest

from app.core.config import get_settings
from app.modules.documents.reuse import READING_CODE, SAME_AS, code_fingerprint
from app.modules.evaluation import reuse as checking
from app.pipelines import code_version
from app.pipelines.code_version import canonical, fingerprint

CODE = """import re
from app.ai.llm import Text, LLMClient
from app.ai.pages import Page

PROMPT = "Read the page"
"""


def test_where_a_file_is_does_not_matter() -> None:
    moved = """import re

from app.infrastructure.ai.llm import (
    LLMClient,
    Text,
)
from app.pipelines.pages import Page

PROMPT = "Read the page"
"""
    assert canonical(CODE) == canonical(moved)
    assert canonical(CODE) == canonical(CODE.replace("\n", "\r\n"))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Read the page", "Read every page"),
        ("import Page", "import OtherPage as Page"),
        ("import re", "import regex as re"),
        ('page"\n', 'page"  # a remark\n'),
    ],
)
def test_what_it_says_does_matter(old: str, new: str) -> None:
    assert old in CODE
    assert canonical(CODE) != canonical(CODE.replace(old, new))


def test_an_equal_version_counts_only_until_the_code_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "one.py").write_text(CODE, encoding="utf-8")
    monkeypatch.setattr(code_version, "APP", tmp_path)
    code_version._fingerprint.cache_clear()
    now = fingerprint({"a.py": "one.py"}, same_as={})
    assert fingerprint({"a.py": "one.py"}, same_as={now: "before"}) == "before"
    (tmp_path / "one.py").write_text(CODE.replace("Read", "Describe"), encoding="utf-8")
    code_version._fingerprint.cache_clear()
    assert fingerprint({"a.py": "one.py"}, same_as={now: "before"}) not in (now, "before")
    code_version._fingerprint.cache_clear()


def test_readings_made_before_the_move_are_still_used() -> None:
    """Fails when the reading code (or document_types.yaml) is changed. If files must now be
    read again, that is right: remove SAME_AS and this test. If the change can't alter a
    reading (a comment), give the new fingerprint the old name in SAME_AS."""
    assert code_fingerprint() in SAME_AS.values()
    now = fingerprint(checking.CHECKING_CODE, same_as=checking.SAME_AS)
    assert now in checking.SAME_AS.values()
    assert (get_settings().domain_dir / "document_types.yaml").is_file()
    assert set(checking.CHECKING_CODE) - set(READING_CODE) == {"match.py", "second_look.py"}
