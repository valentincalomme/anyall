"""The recordings in the docs show commands that work, and every one is on a page."""

import re
import shlex
import shutil
from pathlib import Path

import pytest

from anyall.__main__ import main

ROOT = Path(__file__).parent.parent
FOLDER = ROOT / "docs" / "recordings"
SCRIPTS = sorted(path for path in FOLDER.glob("*.tape") if path.name != "settings.tape")
COMMAND = re.compile(
    r'^Type "python -m anyall (.+)"\n(?:Sleep .+\n)?Enter\nWait\+Screen /(.+)/$', re.MULTILINE
)


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.stem)
def test_the_commands_print_what_the_script_waits_for(
    script: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Otherwise the recording fails after the merge, and the site isn't published."""
    (tmp_path / "src").mkdir()
    shutil.copy(FOLDER / "shop.py", tmp_path / "src")
    monkeypatch.chdir(tmp_path)
    commands = COMMAND.findall(script.read_text(encoding="utf-8"))
    assert commands
    for arguments, expected in commands:
        main(shlex.split(arguments))
        assert re.search(expected, capsys.readouterr().out), arguments


def test_every_recording_is_shown() -> None:
    """The build doesn't look at these images, because they are made after it."""
    made = {
        output
        for script in SCRIPTS
        for output in re.findall(
            r"^Output site/assets/(.+)$", script.read_text(encoding="utf-8"), re.MULTILINE
        )
    }
    shown = {
        name
        for page in (ROOT / "docs").rglob("*.md")
        for name in re.findall(r'src="\.\./\.\./assets/(recordings/.+?)"', page.read_text("utf-8"))
    }
    assert made == {f"recordings/{script.stem}.gif" for script in SCRIPTS}
    assert shown == made
