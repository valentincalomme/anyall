"""The steps of a release that need more than one command. Nothing here publishes anything."""

import argparse
import datetime
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
UNRELEASED = "## Unreleased\n"
VERSION = re.compile(r"\d+\.\d+\.\d+(rc\d+)?")


class ReleaseError(Exception):
    """Something has to be fixed before this version can be released."""


def notes(changelog: str, version: str) -> str:
    """The text under a version's heading.

    A trial version such as 0.2.0rc0 has no heading: its changes are still unreleased.
    """
    version = "Unreleased" if "rc" in version else version
    heading = rf"^## {re.escape(version)}(?: \([\d-]+\))?\n(.*?)(?=^## |\Z)"
    match = re.search(heading, changelog, re.MULTILINE | re.DOTALL)
    if not match or not match[1].strip():
        raise ReleaseError(f"CHANGELOG.md says nothing under {version}.")
    return match[1].strip() + "\n"


def cut(changelog: str, version: str, date: datetime.date) -> str:
    """Give what is under Unreleased a version and a date, and start a new Unreleased.

    A trial version leaves the changelog as it is.
    """
    if not VERSION.fullmatch(version):
        raise ReleaseError(f"{version} is not a version such as 0.1.0 or 0.1.0rc0.")
    if re.search(rf"^## {re.escape(version)}\b", changelog, re.MULTILINE):
        raise ReleaseError(f"CHANGELOG.md already has {version}.")
    notes(changelog, "Unreleased")
    if "rc" in version:
        return changelog
    return changelog.replace(UNRELEASED, f"{UNRELEASED}\n## {version} ({date})\n", 1)


def check(tag: str, project: dict[str, object], changelog: str, repository: str | None) -> None:
    """Refuse a tag that does not fit the version, the changelog or the repository."""
    version = str(project["version"])
    if not VERSION.fullmatch(version):
        raise ReleaseError(f"{version} in pyproject.toml is not a version to release.")
    if tag != f"v{version}":
        raise ReleaseError(f"{tag} does not match the version in pyproject.toml ({version}).")
    notes(changelog, version)
    urls = project["urls"]
    assert isinstance(urls, dict)
    if repository and urls["Repository"] != f"https://github.com/{repository}":
        raise ReleaseError(
            f"This repository is {repository}, but pyproject.toml says {urls['Repository']}. "
            "PyPI only accepts a release from the repository that it knows."
        )


def on_main() -> bool:
    command = ["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"]
    return subprocess.run(command, cwd=ROOT, check=False).returncode == 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, argument in (("cut", "version"), ("notes", "version"), ("check", "tag")):
        commands.add_parser(name).add_argument(argument)
    args = parser.parse_args()
    changelog = CHANGELOG.read_text(encoding="utf-8")
    if args.command == "cut":
        today = datetime.datetime.now(datetime.UTC).date()
        CHANGELOG.write_text(cut(changelog, args.version, today), encoding="utf-8")
    elif args.command == "notes":
        print(notes(changelog, args.version), end="")
    else:
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        check(args.tag, project, changelog, os.environ.get("GITHUB_REPOSITORY"))
        if not on_main():
            raise ReleaseError(f"{args.tag} is not on main. Releases come from main.")


if __name__ == "__main__":
    try:
        main()
    except ReleaseError as error:
        prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else ""
        sys.exit(f"{prefix}{error}")
