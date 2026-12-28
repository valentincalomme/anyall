"""Showing which checks passed and which failed for one input."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from predicate_profiler._checks import Group, name_of
from predicate_profiler._formula import Formula, Known, Node, learn


@dataclass(frozen=True, repr=False)
class Explanation:
    """The result of a check or group, with the results of its parts.

    True when the check passed, so a test can assert it directly. Printing it
    shows every part.
    """

    name: str
    passed: bool | None
    """None if it did not run or raised an error, and nothing else settled it."""
    error: Exception | None = None
    parts: tuple[Explanation, ...] = ()

    def __bool__(self) -> bool:
        return self.passed is True

    @property
    def failed(self) -> list[str]:
        """Names of the single checks that failed or raised an error."""
        return [e.name for e in self._leaves() if e.passed is False or e.error]

    def _leaves(self) -> Iterator[Explanation]:
        if not self.parts:
            yield self
        for part in self.parts:
            yield from part._leaves()

    def _lines(self, depth: int) -> Iterator[str]:
        status = {True: "passed ", False: "failed ", None: "not run"}[self.passed]
        if self.error is not None:
            status = "error  "
        note = f": {self.error!r}" if self.error is not None else ""
        yield f"{status}  {'  ' * depth}{self.name}{note}"
        for part in self.parts:
            yield from part._lines(depth + 1)

    def __str__(self) -> str:
        return "\n".join(self._lines(0))

    __repr__ = __str__


def explain(group: Group, item: Any) -> Explanation:
    """Run all checks on one input, without stopping early, and show each result.

    A check does not run if a check it relies on did not allow it.
    """
    formula = Formula(group)
    known: Known = formula.nothing_known
    errors: dict[int, Exception] = {}
    for i, predicate in enumerate(formula.checks):
        if not formula.is_ready(i, known):
            continue
        try:
            known = learn(known, i, bool(predicate(item)))
        except Exception as error:
            errors[i] = error

    def describe(node: Node) -> Explanation:
        return Explanation(
            name_of(node.predicate),
            node.value(known),
            errors.get(node.position),
            tuple(describe(part) for part in node.parts),
        )

    return describe(formula.root)
