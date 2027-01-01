"""The docs only show tested code, and leave out nothing that is public."""

import ast
import inspect
import re
from pathlib import Path

import pytest

import anyall
from anyall.__main__ import make_parser

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
PAGES = {path: path.read_text(encoding="utf-8") for path in DOCS.rglob("*.md")}
INCLUDE = re.compile(r'^\s*--8<-- "([^":]+)(?::([\w-]+))?"$', re.MULTILINE)
SECTION = re.compile(r"# --8<-- \[start:([\w-]+)\]")


def includes() -> set[tuple[str, str]]:
    """Every file or section that a page shows."""
    return {match for text in PAGES.values() for match in INCLUDE.findall(text)}


def sections() -> set[tuple[str, str]]:
    """Every section that is marked in an example."""
    return {
        (path.relative_to(ROOT).as_posix(), name)
        for path in (ROOT / "tests" / "usage").rglob("*.py")
        for name in SECTION.findall(path.read_text(encoding="utf-8"))
    }


def test_every_include_exists() -> None:
    """A page with a wrong name would show nothing in its place."""
    whole_files = {include for include in includes() if not include[1]}
    assert all((ROOT / path).is_file() for path, _ in whole_files)
    assert includes() - whole_files <= sections()


def test_every_example_is_shown() -> None:
    """An example that no page shows is only work to maintain."""
    assert sections() - includes() == set()


def test_pages_hold_no_python_of_their_own() -> None:
    """Code that is written in a page is never run, so it can be wrong."""
    for path, text in PAGES.items():
        for block in re.findall(r"^```python[^\n]*\n(.*?)^```", text, re.MULTILINE | re.DOTALL):
            assert all(INCLUDE.fullmatch(line) for line in block.splitlines()), path


REFERENCE = PAGES[DOCS / "reference" / "python.md"]
ENTRIES = {
    name: text.split("\n## ")[0]
    for name, text in re.findall(
        r"^### `([\w.]+)`\n(.*?)(?=^### |\Z)", REFERENCE, re.MULTILINE | re.DOTALL
    )
}
PUBLIC = {name: getattr(anyall, name) for name in anyall.__all__} | {
    f"aio.{name}": getattr(anyall.aio, name) for name in anyall.aio.__all__
}
INTERNAL = {
    "Checks": {"formula", "grouped"},
    "Comparison": {"kind"},
    "Explanation": {"kind"},
    "Group": {"decisive"},
    "Plan": {"formula", "group", "kind", "tree"},
    "Profile": {"kind", "recording"},
    "TunedChecks": {"checks", "decisive", "learn", "minimise", "needs", "order", "random"},
    "TuningInfo": {"kind"},
    "Usage": {"data"},
    "aio.Checks": {"needs"},
    "aio.Option": {"data"},
    "aio.Plan": {"kind"},
    "aio.Results": {"decide"},
    "aio.TunedChecks": {"learn", "random", "running", "timed", "trial", "way", "ways"},
    "aio.TuningInfo": {"kind"},
}


def test_everything_public_is_documented() -> None:
    """A new name needs an entry, and an entry needs a name that exists."""
    assert set(ENTRIES) == set(PUBLIC)


@pytest.mark.parametrize("name", [n for n, v in PUBLIC.items() if inspect.isfunction(v)])
def test_signatures_are_up_to_date(name: str) -> None:
    """The reference shows each argument with its default."""
    arguments = [
        f"*{p.name}"
        if p.kind is p.VAR_POSITIONAL
        else p.name
        if p.default is p.empty
        else f"{p.name}={p.default!r}".replace("'", '"')
        for p in inspect.signature(PUBLIC[name]).parameters.values()
        if not (name == "check" and p.name == "func")
    ]
    assert f"{name}({', '.join(arguments)})`" in ENTRIES[name]


@pytest.mark.parametrize("name", [n for n, v in PUBLIC.items() if inspect.isclass(v)])
def test_every_attribute_is_documented(name: str) -> None:
    """What is not for users is listed here, so leaving something out is a choice."""
    found = {a for a in dir(PUBLIC[name]) if not a.startswith("_")}
    found |= set(getattr(PUBLIC[name], "__dataclass_fields__", {}))
    source = inspect.getsource(PUBLIC[name])
    found |= set(re.findall(r"^        self\.([a-z]\w*)(?:: [^=]+)? = ", source, re.MULTILINE))
    rows = re.findall(r"^\| (`.+?) \|", ENTRIES[name], re.MULTILINE)
    documented = {
        entry.removeprefix("await ").split("(")[0]
        for row in rows
        for entry in re.findall(r"`([^`]+)`", row)
    }
    assert found - documented == INTERNAL.get(name, set())
    assert documented <= found


def test_experimental_names_are_marked_everywhere() -> None:
    """The reference and the docstring both warn, because people read one of them."""
    marked = {name for name, text in ENTRIES.items() if text.startswith("\n*[Experimental]")}
    warned = {n for n, v in PUBLIC.items() if "Experimental: " in (inspect.getdoc(v) or "")}
    assert marked == warned
    assert {"plan", "tune", "aio.plan"} <= marked


def test_links_between_pages_work() -> None:
    """A page can move, and the links to it stay behind."""
    for path, text in PAGES.items():
        for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
            assert (path.parent / target).exists(), f"{path}: {target}"


def test_every_page_is_in_the_navigation() -> None:
    """A page that is not in the menu can't be found."""
    config = (ROOT / "zensical.toml").read_text(encoding="utf-8")
    for path in PAGES:
        assert f'"{path.relative_to(DOCS).as_posix()}"' in config, path


def test_every_command_is_documented() -> None:
    """The options come from the code, and the page still has to ask for them."""
    page = PAGES[DOCS / "reference" / "commands.md"]
    (commands,) = (a.choices for a in make_parser()._actions if isinstance(a.choices, dict))
    for name, command in commands.items():
        assert f"\n## {name}\n" in page
        has_options = [a.dest for a in command._actions] != ["help"]
        assert (f'{{{{ options("{name}") }}}}' in page) is has_options, name


def error_messages() -> list[str]:
    """The errors that anyall raises, with `…` for each part that varies.

    Ruff makes sure that every message is in a variable, and that variable is called `msg`.
    """
    found = []
    for path in (ROOT / "src" / "anyall").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            match node:
                case ast.Assign(targets=[ast.Name(id="msg")], value=message):
                    parts = message.values if isinstance(message, ast.JoinedStr) else [message]
                    found.append(
                        "".join(str(p.value) if isinstance(p, ast.Constant) else "…" for p in parts)
                    )
                case ast.Raise(exc=ast.Call(args=[argument])):
                    assert isinstance(argument, ast.Name), f"put the message in msg: {path}"
                case _:
                    pass
    return found


def test_every_error_is_explained() -> None:
    """People search the page for the message they got."""
    page = PAGES[DOCS / "guides" / "problems.md"]
    messages = error_messages()
    assert messages
    assert [m for m in messages if f"| `{m}` |" not in page] == []


def test_links_in_the_readme_lead_to_pages() -> None:
    """PyPI keeps showing the README after a page has moved."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    links = re.findall(r"https://valentincalomme\.github\.io/anyall/(?:dev/)?([\w/-]*)[)#]", text)
    assert links
    for link in links:
        page = DOCS / link
        assert (page / "index.md").is_file() or page.with_suffix(".md").is_file(), link
