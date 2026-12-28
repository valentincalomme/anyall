"""The docs only show tested code, and leave out nothing that is public."""

import re
from pathlib import Path

import anyall
from anyall.__main__ import make_parser

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
PAGES = {path: path.read_text(encoding="utf-8") for path in DOCS.rglob("*.md")}
INCLUDE = re.compile(r'^\s*--8<-- "([^":]+)(?::([\w-]+))?"$', re.MULTILINE)
SECTION = re.compile(r"# --8<-- \[start:([\w-]+)\]")


def includes() -> set[tuple[str, str]]:
    return {match for text in PAGES.values() for match in INCLUDE.findall(text)}


def sections() -> set[tuple[str, str]]:
    return {
        (path.relative_to(ROOT).as_posix(), name)
        for path in (ROOT / "tests" / "usage").rglob("*.py")
        for name in SECTION.findall(path.read_text(encoding="utf-8"))
    }


def test_every_include_exists() -> None:
    whole_files = {include for include in includes() if not include[1]}
    assert all((ROOT / path).is_file() for path, _ in whole_files)
    assert includes() - whole_files <= sections()


def test_every_example_is_shown() -> None:
    assert sections() - includes() == set()


def test_pages_hold_no_python_of_their_own() -> None:
    for path, text in PAGES.items():
        for block in re.findall(r"^```python[^\n]*\n(.*?)^```", text, re.MULTILINE | re.DOTALL):
            assert all(INCLUDE.fullmatch(line) for line in block.splitlines()), path


def test_everything_public_is_documented() -> None:
    page = (DOCS / "reference.md").read_text(encoding="utf-8")
    names = re.findall(r"^## `([\w.]+)", page, re.MULTILINE)
    public = set(anyall.__all__) | {f"aio.{name}" for name in anyall.aio.__all__}
    assert set(names) == public


def test_links_between_pages_work() -> None:
    for path, text in PAGES.items():
        for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
            assert (path.parent / target).exists(), f"{path}: {target}"


def test_every_page_is_in_the_navigation() -> None:
    config = (ROOT / "zensical.toml").read_text(encoding="utf-8")
    for path in PAGES:
        assert f'"{path.relative_to(DOCS).as_posix()}"' in config, path


def test_every_command_option_is_documented() -> None:
    page = (DOCS / "migrate.md").read_text(encoding="utf-8")
    (commands,) = (a.choices for a in make_parser()._actions if isinstance(a.choices, dict))
    for name, command in commands.items():
        assert f"anyall {name}" in page
        for option in command._option_string_actions:
            assert option in {"-h", "--help"} or f"`{option}" in page, option
