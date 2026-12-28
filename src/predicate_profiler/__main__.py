"""The command line: `python -m predicate_profiler find src`."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from predicate_profiler._find import HIDDEN, find, report


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m predicate_profiler")
    commands = parser.add_subparsers(dest="command", required=True)
    finding = commands.add_parser(
        "find",
        help="find checks in existing code that may be worth migrating",
        description="Find checks in existing code that may be worth migrating. "
        "The code is only read, never run, so the speeds are guesses.",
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
    return parser


def main(arguments: Sequence[str] | None = None) -> None:
    parser = make_parser()
    options = parser.parse_args(arguments)
    if missing := [str(path) for path in options.paths if not path.exists()]:
        parser.error(f"not found: {', '.join(missing)}")
    findings, unread = find(options.paths, options.slow)
    show = [verdict for verdict, option in HIDDEN.items() if getattr(options, option[2:])]
    print(report(findings, unread, show))


if __name__ == "__main__":
    main()
