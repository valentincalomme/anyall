"""The output on the pages is what the examples really print."""

import json
import re
import runpy
from collections.abc import Callable
from pathlib import Path

import pytest

from anyall import checks

ROOT = Path(__file__).parent.parent
MEASURED = re.compile(r"-?\d[\d.,]*(?: ?(?:%|µs|ms|s)(?!\w))?")


def blocks(page: str, language: str) -> list[str]:
    """The blocks of a page in one language, with included files filled in."""
    text = (ROOT / "docs" / page).read_text(encoding="utf-8")
    text = re.sub(
        r'^--8<-- "([^":]+)"$',
        lambda m: (ROOT / m[1]).read_text(encoding="utf-8").rstrip("\n"),
        text,
        flags=re.MULTILINE,
    )
    return re.findall(rf"^```{language}\n(.*?)^```", text, re.MULTILINE | re.DOTALL)


def example(file: str, name: str) -> Callable[..., None]:
    """The test with the code of a page."""
    function = runpy.run_path(str(ROOT / "tests" / "usage" / file))[name]
    assert callable(function)
    return function


def words(text: str) -> list[str]:
    """The text without what was measured. The tests run on a fake clock, so that differs."""
    return MEASURED.sub("#", text).split()


def test_get_started(capsys: pytest.CaptureFixture[str]) -> None:
    """The first output people compare with their own has to be right."""
    example("test_start.py", "test_getting_started")()
    printed = capsys.readouterr().out
    explained, profiled = blocks("start/index.md", "text")
    assert printed.startswith(explained)
    # Below this table, the suggestion depends on times that are zero on the fake clock.
    table = profiled.partition("current order")[0]
    assert words(printed.removeprefix(explained))[: len(words(table))] == words(table)


def test_the_tutorial(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Readers follow it step by step, so each report looks like the real one."""
    example("test_tutorial.py", "test_tutorial")(tmp_path, monkeypatch)
    example("test_tutorial.py", "test_tutorial_async")()
    printed = capsys.readouterr().out.removeprefix("rejected\n")  # shown in the text itself
    assert words(printed) == words("".join(blocks("start/tutorial.md", "text")))


def test_an_explanation_as_json() -> None:
    """Programs are written after this example, so its keys have to exist."""

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def in_stock(order: dict[str, int]) -> bool:
        return order["lines"] < 3

    explanation = checks(has_lines, in_stock, name="order_checks")({"lines": 5}).explain()
    (shown,) = blocks("guides/data.md", "json")
    assert json.loads(shown) == explanation.dict()
