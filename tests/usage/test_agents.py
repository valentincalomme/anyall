"""The instructions for coding agents are true, and agents can find them.

An agent follows them without checking, so a mistake there costs more than in a page that
a person reads.
"""

import re
from pathlib import Path

import pytest

import anyall
from anyall._skill import FOLDERS, MARK, SKILL

DOCS = Path(__file__).parents[2] / "docs"
SITE = "https://valentincalomme.github.io/anyall/"
TEXT = SKILL.read_text(encoding="utf-8")


class TestAgentsCanFindThem:
    """Tools look in a fixed place, and skip a skill that breaks the rules."""

    def test_where_tools_look_in_a_package(self) -> None:
        """See https://library-skills.io/create/."""
        package = Path(anyall.__file__).parent
        assert package / ".agents/skills/anyall/SKILL.md" == SKILL

    def test_in_the_right_format(self) -> None:
        """See https://agentskills.io/specification."""
        _, header, _ = TEXT.split("---\n", maxsplit=2)
        fields = dict(line.split(": ", maxsplit=1) for line in header.splitlines())
        assert fields.keys() == {"name", "description"}
        assert fields["name"] == SKILL.parent.name
        assert len(fields["description"]) <= 1024, "the description is too long"
        # In YAML, these would start something else than text.
        assert not re.search(r": | #", fields["description"])

    def test_the_command_recognises_its_own_file(self) -> None:
        """Otherwise it would refuse to replace what it wrote itself."""
        assert MARK in SKILL.read_bytes()
        assert [folder for folder in FOLDERS if f"`{folder}`" not in TEXT] == []


class TestWhatTheySayIsTrue:
    """Everything that an agent could copy works."""

    def test_the_example_works(self, capsys: pytest.CaptureFixture[str]) -> None:
        """It shows a group, and a check that relies on another one."""
        [example] = re.findall(r"```python\n(.*?)```", TEXT, flags=re.DOTALL)
        exec(example, {})
        assert (
            capsys.readouterr().out
            == """\
passed   has_lines
passed   some
failed     is_paid
passed     has_credit
failed   first_line_in_stock
"""
        )

    def test_what_is_experimental_is_marked_so(self) -> None:
        """The stability page decides, and the docstrings follow it."""
        _, _, rest = TEXT.partition("## What can still change\n")
        stable, _, experimental = rest.partition("The rest is experimental")
        for name in ("checks", "some", "every", "profile", "compare"):
            assert f"`{name}`" in stable
            assert "Experimental" not in (getattr(anyall, name).__doc__ or ""), name
        for name in ("plan", "tune", "aio"):
            assert f"| `{name}` |" in experimental
            assert "Experimental" in (getattr(anyall, name).__doc__ or ""), name

    def test_all_of_aio_is_marked_as_experimental(self) -> None:
        """An editor shows the docstring of one function, not that of the module."""
        names = [name for name in anyall.aio.__all__ if name != "Comparison"]
        marked = [n for n in names if "Experimental" in (getattr(anyall.aio, n).__doc__ or "")]
        assert marked == names

    def test_the_links_go_to_pages(self) -> None:
        """The pages of the site have the names of the files."""
        pages = re.findall(rf"\({re.escape(SITE)}([^)]+)/\)", TEXT)
        assert pages, "there are no links"
        assert [page for page in pages if not (DOCS / f"{page}.md").is_file()] == []
