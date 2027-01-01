"""Facts that are written in more than one file.

Nobody should have to remember the other places. If a fact changes in one file, the test
fails and names the file that still has to follow.
"""

import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def read(path: str) -> str:
    """The text of a file in the repository."""
    return (ROOT / path).read_text(encoding="utf-8")


def table(path: str, heading: str) -> list[str]:
    """The names in the first column of the table with this heading."""
    _, _, rest = read(path).partition(f"| {heading} |")
    rows, _, _ = rest.partition("\n\n")
    return re.findall(r"^\| `([^`]+)`", rows, flags=re.MULTILINE)


class TestPythonVersions:
    """The classifiers in pyproject.toml say which versions of Python are supported."""

    supported = re.findall(r"Python :: (3\.\d+)", "\n".join(PROJECT["classifiers"]))
    oldest, newest = supported[0], supported[-1]

    def test_installers_accept_them(self) -> None:
        """Otherwise pip installs it on a Python version that nobody tested."""
        assert PROJECT["requires-python"] == f">={self.oldest}"

    def test_the_justfile_has_them(self) -> None:
        """The recipes name the oldest and newest version, and the one after that."""
        text = read("justfile")
        named = dict(re.findall(r'^(\w+) := "(3\.\d+)"', text, flags=re.MULTILINE))
        minor = int(self.newest.removeprefix("3."))
        assert named == {
            "oldest": self.oldest,
            "newest": self.newest,
            "upcoming": f"3.{minor + 1}",
        }
        assert re.findall(r'\(test-on "([^"]+)"\)', text) == self.supported

    @pytest.mark.parametrize("workflow", ["ci", "full-tests"])
    def test_the_workflows_test_them(self, workflow: str) -> None:
        """A new version has to be added to both lists."""
        text = read(f".github/workflows/{workflow}.yml")
        listed = re.findall(r'^ +- "(3\.\d+)"$', text, flags=re.MULTILINE)
        assert listed == self.supported

    def test_other_systems_test_the_oldest_and_newest(self) -> None:
        """Pull requests leave out the versions in between on macOS and Windows."""
        text = read(".github/workflows/ci.yml")
        found = re.findall(r'\{ os: (\w+), python: "([^"]+)" \}', text)
        assert found == [
            (system, version)
            for system in ("macos", "windows")
            for version in (self.oldest, self.newest)
        ]


class TestChanges:
    """How a change is described, from the commit to the changelog."""

    page = "docs/contributing/pull-requests.md"

    def test_the_types_of_commits_are_explained(self) -> None:
        """Commitizen accepts what its pattern lists."""
        [types] = re.findall(r"\((feat\|[a-z|]+)\)", read(".config/commitizen.toml"))
        assert table(self.page, "Type") == types.split("|")

    def test_the_kinds_of_entries_are_explained(self) -> None:
        """Towncrier makes a heading for each, and a hook checks the name of the file."""
        settings = tomllib.loads(read(".config/towncrier.toml"))["tool"]["towncrier"]
        kinds = [kind["name"].lower() for kind in settings["type"]]
        [accepted] = re.findall(r"\((added\|[a-z|]+)\)", read(".pre-commit-config.yaml"))
        assert table(self.page, "Kind") == kinds
        assert accepted.split("|") == kinds

    def test_the_changelog_has_this_version(self) -> None:
        """A version that was set without `just release` would have no release notes."""
        assert f"\n## {PROJECT['version']} (" in read("CHANGELOG.md")


def test_the_badge_for_coverage_finds_the_limit() -> None:
    """The badge asks shields.io for a value in a file on main."""
    address = r"main%2F([^&]+)&query=%24\.([\w.]+)"
    [(path, query)] = re.findall(address, read("README.md"))
    value = tomllib.loads(read(path.replace("%2F", "/")))
    for key in query.split("."):
        value = value[key]
    assert isinstance(value, int), f"{query} in {path} is not the limit"


def test_hooks_have_no_versions_of_their_own() -> None:
    """A hook from another repository can run another version than uv.lock has."""
    hooks = read(".pre-commit-config.yaml")
    sources = set(re.findall(r"^ *- repo: (\S+)", hooks, flags=re.MULTILINE))
    assert sources == {"builtin", "local"}, (
        "add the tool to pyproject.toml and `just lint` instead of a hook"
    )


def test_the_commands_for_contributors_exist() -> None:
    """A recipe in the justfile can get another name."""
    recipes = set(re.findall(r"^([a-z][\w-]*)(?: .*?)?:(?!=)", read("justfile"), re.MULTILINE))
    pages = ["CONTRIBUTING.md", "changes/README.md"]
    pages += [path.relative_to(ROOT).as_posix() for path in (ROOT / "docs").rglob("*.md")]
    used = {
        (page, name)
        for page in pages
        for name in re.findall(r"(?:`|^)just ([a-z][\w-]*)", read(page), flags=re.MULTILINE)
    }
    assert used
    assert {(page, name) for page, name in used if name not in recipes} == set()


def test_the_required_check_waits_for_every_job() -> None:
    """The rules of main only see `ci passed`, so a job it misses can fail freely."""
    _, _, text = read(".github/workflows/ci.yml").partition("\njobs:\n")
    jobs = re.findall(r"^  ([\w-]+):$", text, flags=re.MULTILINE)
    [needs] = re.findall(r"^    needs: \[(.+)\]$", text, flags=re.MULTILINE)
    assert [*needs.split(", "), "passed"] == jobs
