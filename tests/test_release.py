"""A release only goes out when the tag, the version and the changelog agree."""

import datetime
import re
from pathlib import Path

import pytest
import release

ROOT = Path(__file__).parent.parent
BEFORE = "# Changelog\n\n## Unreleased\n\n- New.\n\n## 0.1.0 (2027-01-01)\n\n- Old.\n"
PROJECT: dict[str, object] = {
    "version": "0.1.0",
    "urls": {"Repository": "https://github.com/someone/anyall"},
}


def test_cut_moves_the_unreleased_changes_to_the_version() -> None:
    after = release.cut(BEFORE, "0.2.0", datetime.date(2027, 2, 3))
    assert "## Unreleased\n\n## 0.2.0 (2027-02-03)\n\n- New.\n\n## 0.1.0" in after
    assert release.notes(after, "0.2.0") == "- New.\n"
    assert release.notes(after, "0.1.0") == "- Old.\n"


def test_a_trial_version_leaves_its_changes_unreleased() -> None:
    assert release.cut(BEFORE, "0.2.0rc0", datetime.date(2027, 2, 3)) == BEFORE
    assert release.notes(BEFORE, "0.2.0rc0") == "- New.\n"
    release.check("v0.2.0rc0", PROJECT | {"version": "0.2.0rc0"}, BEFORE, "someone/anyall")


@pytest.mark.parametrize("version", ["0.1.0", "0.2", "v0.2.0", "0.2.0.dev0", "0.2.0-rc0"])
def test_cut_refuses_a_wrong_version(version: str) -> None:
    with pytest.raises(release.ReleaseError):
        release.cut(BEFORE, version, datetime.date(2027, 2, 3))


def test_cut_refuses_an_empty_release() -> None:
    after = release.cut(BEFORE, "0.2.0", datetime.date(2027, 2, 3))
    with pytest.raises(release.ReleaseError, match="nothing under Unreleased"):
        release.cut(after, "0.3.0", datetime.date(2027, 3, 4))


def test_check_accepts_a_tag_that_fits() -> None:
    release.check("v0.1.0", PROJECT, BEFORE, "someone/anyall")


@pytest.mark.parametrize(
    ("tag", "version", "repository", "message"),
    [
        ("v0.2.0", "0.1.0", "someone/anyall", "does not match"),
        ("v0.2.0", "0.2.0", "someone/anyall", "nothing under 0.2.0"),
        ("v0.1.0.dev0", "0.1.0.dev0", "someone/anyall", "not a version to release"),
        ("v0.1.0", "0.1.0", "someone/old-name", "someone/old-name"),
    ],
)
def test_check_refuses_a_tag_that_does_not_fit(
    tag: str, version: str, repository: str, message: str
) -> None:
    with pytest.raises(release.ReleaseError, match=message):
        release.check(tag, PROJECT | {"version": version}, BEFORE, repository)


def test_the_changelog_has_a_place_for_new_changes() -> None:
    assert release.UNRELEASED in release.CHANGELOG.read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_links_also_work_outside_the_repository(name: str) -> None:
    """PyPI shows the README and a GitHub release shows the changelog, without the files."""
    text = (ROOT / name).read_text(encoding="utf-8")
    assert re.findall(r"\]\((?!https://)[^)]*\)", text) == []


def test_links_to_files_in_the_repository_work() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    files = re.findall(r"github\.com/valentincalomme/anyall/blob/main/([^)#]+)", text)
    assert files
    assert [file for file in files if not (ROOT / file).is_file()] == []


def test_the_example_in_the_readme_works(capsys: pytest.CaptureFixture[str]) -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    (code,) = re.findall(r"^```python\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    (output,) = re.findall(r"^```text\n(.*?)^```", text, re.MULTILINE | re.DOTALL)
    exec(code, {})
    assert capsys.readouterr().out == output
