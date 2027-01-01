"""`python -m anyall skill` writes instructions for coding agents to a project."""

from pathlib import Path

import pytest

from anyall.__main__ import main
from anyall._skill import FOLDERS, SKILL

SHARED, CLAUDE = (Path(folder) / "anyall" / "SKILL.md" for folder in FOLDERS)


@pytest.fixture(autouse=True)
def _project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Work in an empty directory."""
    monkeypatch.chdir(tmp_path)


class TestSkill:
    """The instructions end up in the project, and nothing else gets lost."""

    def test_writes_the_same_file_for_all_agents(self, capsys: pytest.CaptureFixture[str]) -> None:
        """It names the files, because people have to commit them."""
        main(["skill"])
        assert capsys.readouterr().out == f"Written to {SHARED}\nWritten to {CLAUDE}\n"
        assert SHARED.read_bytes() == CLAUDE.read_bytes() == SKILL.read_bytes()

    def test_replaces_what_an_earlier_version_wrote(self) -> None:
        """People run it again after an update."""
        main(["skill"])
        SHARED.write_bytes(SKILL.read_bytes() + b"Old advice")
        main(["skill"])
        assert SHARED.read_bytes() == SKILL.read_bytes()

    def test_leaves_instructions_of_your_own_alone(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Nothing is written at all, so that both directories say the same."""
        CLAUDE.parent.mkdir(parents=True)
        CLAUDE.write_text("My own advice", encoding="utf-8")
        with pytest.raises(SystemExit) as stopped:
            main(["skill"])
        assert stopped.value.code == 2
        assert f"{CLAUDE} was not written by anyall" in capsys.readouterr().err
        assert CLAUDE.read_text(encoding="utf-8") == "My own advice"
        assert not SHARED.exists(), "the other file was written"

    def test_does_not_write_through_a_link(self, tmp_path: Path) -> None:
        """Library Skills links to the installed package, which has to stay as it is."""
        package = tmp_path / "package"
        package.mkdir()
        old = SKILL.read_bytes() + b"Older version"
        (package / "SKILL.md").write_bytes(old)
        SHARED.parent.parent.mkdir(parents=True)
        try:
            SHARED.parent.symlink_to(package, target_is_directory=True)
        except OSError:
            pytest.skip("Windows only lets some users make links")
        with pytest.raises(SystemExit):
            main(["skill"])
        assert (package / "SKILL.md").read_bytes() == old
