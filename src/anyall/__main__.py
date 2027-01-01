"""The command line, such as `python -m anyall find src`."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from anyall._find import HIDDEN, find, report
from anyall._skill import SkillError, write_skill


def make_parser() -> argparse.ArgumentParser:
    """The commands and their options, which the documentation is compared with."""
    parser = argparse.ArgumentParser(prog="python -m anyall")
    commands = parser.add_subparsers(dest="command", required=True)
    finding = commands.add_parser(
        "find",
        help="find conditions where the order of the checks may matter",
        description="Find conditions where the order of the checks may matter. "
        "The code is only read, never run, so the speeds are guesses. "
        "Experimental: this command can change in any release.",
    )
    finding.add_argument("paths", nargs="+", type=Path, help="Python files or folders")
    finding.add_argument(
        "--slow",
        action="append",
        default=[],
        metavar="NAME",
        help="a function you know to be slow; can be repeated",
    )
    finding.add_argument("--unclear", action="store_true", help="show checks of unknown speed")
    finding.add_argument("--leave", action="store_true", help="show checks to leave as they are")
    finding.add_argument("--tests", action="store_true", help="show tests with several asserts")
    finding.add_argument("--json", action="store_true", help="print everything found as JSON")
    commands.add_parser(
        "skill",
        help="write instructions for coding agents to the current directory",
        description="Write instructions that tell coding agents how to use anyall to "
        "`.agents/skills` and `.claude/skills` in the current directory. This replaces what "
        "an earlier version wrote. If one of the files is your own, nothing is written.",
    )
    return parser


def main(arguments: Sequence[str] | None = None) -> None:
    """Run the command line."""
    parser = make_parser()
    options = parser.parse_args(arguments)
    if options.command == "skill":
        try:
            written = write_skill(Path())
        except SkillError as error:
            parser.error(str(error))
        for path in written:
            print(f"Written to {path}")
        return
    if missing := [str(path) for path in options.paths if not path.exists()]:
        parser.error(f"not found: {', '.join(missing)}")
    found = find(options.paths, options.slow)
    if options.json:
        print(found.json(indent=2))
        return
    show = [verdict for verdict, option in HIDDEN.items() if getattr(options, option[2:])]
    print(report(found, show))


if __name__ == "__main__":
    main()
