"""The docs only show tested code, and leave out nothing that is public."""

import ast
import inspect
import re
from collections.abc import Callable
from itertools import pairwise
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
# Each entry on the page, with the patterns of the names that it leaves out
ENTRIES = {
    name: re.findall(r'^        - "!(.+)"$', options, re.MULTILINE)
    for name, options in re.findall(
        r"^::: anyall\.([\w.]+)\n((?:    .*\n)*)", REFERENCE, re.MULTILINE
    )
}
PUBLIC = {name: getattr(anyall, name) for name in anyall.__all__ if name != "aio"} | {
    f"aio.{name}": getattr(anyall.aio, name) for name in anyall.aio.__all__
}
CLASSES = [name for name, value in PUBLIC.items() if inspect.isclass(value)]
EXPERIMENTAL = {"Plan", "TunedChecks", "TuningInfo", "Usage", "plan", "tune"} | {
    name for name in PUBLIC if name.startswith("aio.")
}


def described(owner: type) -> set[str]:
    """Attributes and methods with a docstring, which is where the reference gets its text."""
    found = set()
    [node] = ast.parse(inspect.getsource(owner)).body
    assert isinstance(node, ast.ClassDef)
    for body in (node.body, *(f.body for f in node.body if isinstance(f, ast.FunctionDef))):
        for statement, following in pairwise(body):
            if isinstance(following, ast.Expr) and isinstance(following.value, ast.Constant):
                match statement:
                    case ast.AnnAssign(target=ast.Name(id=name) | ast.Attribute(attr=name)):
                        found.add(name)
                    case ast.Assign(targets=[ast.Attribute(attr=name)]):
                        found.add(name)
                    case _:
                        pass
    explained = {a for a in dir(owner) if inspect.getdoc(inspect.getattr_static(owner, a))}
    return found | explained


def test_everything_public_is_documented() -> None:
    """A new name needs an entry, and an entry needs a name that exists."""
    assert set(ENTRIES) == set(PUBLIC)


@pytest.mark.parametrize("name", CLASSES)
def test_every_attribute_is_documented(name: str) -> None:
    """What is not for users is left out on the page, so leaving something out is a choice."""
    owner = PUBLIC[name]
    found = {a for a in dir(owner) if not a.startswith("_")}
    found |= set(getattr(owner, "__dataclass_fields__", {}))
    source = inspect.getsource(owner)
    found |= set(re.findall(r"^        self\.([a-z]\w*)(?:: [^=]+)? = ", source, re.MULTILINE))
    config = (ROOT / "zensical.toml").read_text(encoding="utf-8")
    [usual] = re.findall(r"^filters = \[(.+?)\]", config, re.MULTILINE)
    patterns = ENTRIES[name] or re.findall(r'"!([^"]+)"', usual)
    shown = {a for a in found if not any(re.search(p, a) for p in patterns)}
    assert shown - described(owner) == set()
    own = [p for p in ENTRIES[name] if p not in {"^_", "^kind$"}]
    assert [p for p in own if not any(re.search(p, a) for a in found)] == []


def functions() -> dict[str, Callable[..., object]]:
    """Every public function, and every method of a public class."""
    return {n: v for n, v in PUBLIC.items() if inspect.isfunction(v)} | {
        f"{name}.{method}": value
        for name in CLASSES
        for method, value in inspect.getmembers(PUBLIC[name], inspect.isfunction)
        if not method.startswith("_") and not any(re.search(p, method) for p in ENTRIES[name])
    }


@pytest.mark.parametrize("name", functions())
def test_every_argument_is_documented(name: str) -> None:
    """The reference has a table of them, and help() shows them too."""
    function = functions()[name]
    _, _, section = (inspect.getdoc(function) or "").partition("\nArgs:\n")
    documented = re.findall(r"^    (\w+): ", section, re.MULTILINE)
    assert documented == [p for p in inspect.signature(function).parameters if p != "self"]


def test_experimental_names_are_marked() -> None:
    """The reference shows the docstring, and so do editors."""
    warned = {n for n, v in PUBLIC.items() if "Experimental: " in (inspect.getdoc(v) or "")}
    assert warned == EXPERIMENTAL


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
