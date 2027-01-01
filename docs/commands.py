"""Gives the pages what the code knows: the options of the commands, and what was measured."""

import argparse
import json
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING

from anyall.__main__ import make_parser

if TYPE_CHECKING:
    from zensical.extensions.macros import MacroEnv

RESULTS = Path(__file__).parent.parent / "benchmarks" / "results.json"


def define_env(env: "MacroEnv") -> None:
    """Make these available. Zensical calls this for a page."""
    env.variables["results"] = json.loads(RESULTS.read_text(encoding="utf-8"))
    env.macro(options)
    env.macro(number)
    env.macro(percent)
    env.macro(change)
    env.macro(measured)


def number(value: float | Sequence[float], digits: int = 0) -> str:
    """Write a number with this many decimals. Of several runs, it is the median."""
    return f"{_middle(value):,.{digits}f}"


def percent(share: float, digits: int = 0) -> str:
    """Write a share from 0 to 1 as a percentage."""
    return f"{share:.{digits}%}"


def change(before: float | Sequence[float], after: float | Sequence[float]) -> str:
    """Write how much less or more the second is, as a percentage without a sign."""
    return percent(abs(1 - _middle(after) / _middle(before)))


def _middle(value: float | Sequence[float]) -> float:
    return median(value) if isinstance(value, Sequence) else value


def measured() -> str:
    """Write a table of when and where each script measured what the pages show."""
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    rows = ["| Script | Measured on | With |", "| --- | --- | --- |"]
    for script, cases in sorted(results.items()):
        days = sorted({case["measured"] for case in cases.values()})
        places = sorted({case["environment"] for case in cases.values()})
        rows.append(f"| `{script}.py` | {', '.join(days)} | {'; '.join(places)} |")
    return "\n".join(rows)


def options(name: str) -> str:
    """Write a table of the options of a command, with their help."""
    [commands] = [a for a in make_parser()._actions if isinstance(a, argparse._SubParsersAction)]
    command = commands.choices[name]
    # Otherwise the terminal that builds the site decides on these
    command.formatter_class = partial(argparse.HelpFormatter, width=80)
    command.color = False
    formatter = command._get_formatter()
    rows = ["| Option | Meaning |", "| --- | --- |"]
    for action in command._get_optional_actions():
        if action.dest != "help":
            text = formatter._expand_help(action)
            usage = formatter._format_action_invocation(action)
            rows.append(f"| `{usage}` | {text[0].upper()}{text[1:]} |")
    return "\n".join(rows)
