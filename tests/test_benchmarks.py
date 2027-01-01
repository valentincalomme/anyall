"""What the benchmarks measure reaches the documentation."""

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).parent.parent
FOLDER = ROOT / "benchmarks"
SCRIPTS = sorted(path.stem for path in FOLDER.glob("*.py") if path.stem != "results")


@pytest.fixture
def results(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The module that saves results, with a file of its own."""
    spec = importlib.util.spec_from_file_location("results", FOLDER / "results.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "results.json"
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(module, "RESULTS", path)
    return module


def test_measuring_a_case_again_keeps_the_others(results: ModuleType) -> None:
    """Some scripts run once for each case, such as a slow and a fast database."""
    results.save("postgres", "near", written_ms=2.0)
    results.save("postgres", "far", written_ms=21.0)
    results.save("postgres", "near", written_ms=3.0)
    saved = json.loads(results.RESULTS.read_text(encoding="utf-8"))
    assert {case: each["written_ms"] for case, each in saved["postgres"].items()} == {
        "near": 3.0,
        "far": 21.0,
    }


def test_results_say_when_and_where_they_were_measured(results: ModuleType) -> None:
    """Numbers of another computer can't be compared, so a reader has to know."""
    results.save("drift", "small", fixed_us=[1.23456789], inputs=20_000)
    saved = json.loads(results.RESULTS.read_text(encoding="utf-8"))["drift"]["small"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\d", saved["measured"])
    assert re.fullmatch(r"Python 3\.\d+ on \w+, \d+ cores", saved["environment"])
    assert saved["fixed_us"] == [1.2346]
    assert saved["inputs"] == 20_000


@pytest.mark.parametrize("script", SCRIPTS)
def test_every_script_saves_what_a_page_shows(script: str) -> None:
    """A number that is copied by hand stays behind when someone measures again."""
    saved = json.loads((FOLDER / "results.json").read_text(encoding="utf-8"))
    pages = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "docs").rglob("*.md"))
    text = (FOLDER / f"{script}.py").read_text(encoding="utf-8")
    assert re.search(rf'save\(\s*"{script}"', text)
    assert saved[script]
    assert re.search(rf"results\.{script}\b", pages)
