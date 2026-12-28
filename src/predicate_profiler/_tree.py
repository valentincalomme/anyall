"""The steps of a plan."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Test:
    """A yes/no question about a property of the input."""

    __test__ = False  # not a test class for pytest

    name: str
    measure: Callable[[Any], Any]
    is_threshold: bool
    against: Any

    def __call__(self, value: Any) -> bool:
        return bool(value < self.against if self.is_threshold else value == self.against)

    def condition(self, variable: str) -> str:
        return f"{variable} {'<' if self.is_threshold else '=='} {self.against!r}"


@dataclass(frozen=True)
class Ask:
    """Run a check, then continue depending on its result."""

    check: int
    passed: Tree
    failed: Tree


@dataclass(frozen=True)
class Split:
    """Continue depending on a property of the input."""

    test: Test
    yes: Tree
    no: Tree


@dataclass(frozen=True)
class Unseen:
    """No sample input got here: run what is left in the written order."""


Tree = Ask | Split | Unseen | bool
"""The next step, or the answer."""
