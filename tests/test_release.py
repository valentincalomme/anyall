"""What people see outside the repository: the README on PyPI and the notes of a release."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and a GitHub release shows the changelog, without the files."""
    text = (ROOT / name).read_text(encoding="utf-8")
    assert re.findall(r"\]\((?!https://)[^)]*\)", text) == []


def test_links_to_files_in_the_repository_work() -> None:
    """A file can move, and a link from PyPI would then be dead."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    files = re.findall(r"github\.com/valentincalomme/anyall/blob/main/([^)#]+)", text)
    assert files
    assert [file for file in files if not (ROOT / file).is_file()] == []


def test_the_example_in_the_readme_works(capsys: pytest.CaptureFixture[str]) -> None:
    """It is the first thing that people try, with the output that it promises."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    (code,) = re.findall(r"^```python\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    (output,) = re.findall(r"^```text\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    exec(code, {})
    assert capsys.readouterr().out == output
