"""The results of checks for one input, computed as `all` or `any` asks for them."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar, NoReturn

from anyall._checks import Group, Predicate, name_of, passes
from anyall._data import Data, Plain, Status, as_json
from anyall._formula import Formula, Node
from anyall._tree import Ask, Split, Tree

Decide = Callable[[Iterable[object]], bool]
"""The builtin `all` or `any`."""


def decisive_result(decide: Decide) -> bool:
    """The result that makes `all` or `any` stop."""
    if decide is all:
        return False
    if decide is any:
        return True
    msg = "the first argument must be the builtin all or any"
    raise TypeError(msg)


@dataclass(frozen=True, repr=False)
class Explanation(Data):
    """What each check returned for one input. Print it to see them all.

    A check is skipped if a check that it relies on did not pass.
    """

    kind: ClassVar[str] = "explanation"

    name: str
    """Name of the check."""
    passed: bool | None
    """None if it was skipped or raised an error, and nothing else settled it.

    Also None for all checks together, because that depends on whether you use `all` or `any`.
    """
    error: Exception | None = None
    """The error that the check raised."""
    parts: tuple[Explanation, ...] = ()
    """An explanation for each check, and for each part of a group."""

    @property
    def failed(self) -> list[str]:
        """Names of the single checks that failed or raised an error."""
        if self.parts:
            return [name for part in self.parts for name in part.failed]
        return [self.name] if self.passed is False or self.error else []

    @property
    def status(self) -> Status:
        """What became of the check: `"passed"`, `"failed"`, `"error"` or `"skipped"`."""
        if self.error is not None:
            return "error"
        if self.passed is None:
            return "skipped"
        return "passed" if self.passed else "failed"

    def dict(self, *, messages: bool = False) -> Plain:
        """All of it as plain data that `json.dumps` accepts.

        Args:
            messages: Also include the text of errors. It can quote the input, so by default
                an error is given by its type alone.
        """
        content = super().dict()
        content["checks"] = [part._as_check(messages) for part in self.parts]
        return content

    def json(self, *, indent: int | None = None, messages: bool = False) -> str:
        """All of it as JSON.

        Args:
            indent: Spaces for each level. By default, everything is on one line.
            messages: Also include the text of errors, as in `dict`.
        """
        return as_json(self.dict(messages=messages), indent=indent)

    def _content(self) -> Plain:
        return {"name": self.name, "failed": self.failed}

    def _as_check(self, messages: bool) -> Plain:
        content: Plain = {
            "name": self.name,
            "status": self.status,
            "error": type(self.error).__name__ if self.error is not None else None,
        }
        if messages:
            content["message"] = str(self.error) if self.error is not None else None
        content["checks"] = [part._as_check(messages) for part in self.parts]
        return content

    def __bool__(self) -> NoReturn:
        msg = "an explanation is not true or false; use all() or any() on the results"
        raise TypeError(msg)

    def _lines(self, depth: int) -> Iterator[str]:
        status = self.status.replace("_", " ")
        note = f": {self.error!r}" if self.error is not None else ""
        yield f"{status:<7}  {'  ' * depth}{self.name}{note}"
        for part in self.parts:
            yield from part._lines(depth + 1)

    def __str__(self) -> str:
        return "\n".join(line for part in self.parts for line in part._lines(0))

    __repr__ = __str__


class Results:
    """An iterable with the result of each check. Pass it to `all` or `any`.

    A check runs when its result is asked for, and never twice, so what `all`
    already found out is reused when you iterate again or ask for an explanation.
    If a check raises an error, iterating raises it too.

    `bool(results)` raises `TypeError`, so that a forgotten `all` does not go unnoticed.
    Printing shows what ran so far, without running anything.
    """

    def __init__(self, name: str, formula: Formula, tree: Tree | None, item: Any) -> None:
        self._name = name
        self._formula = formula
        self._parts = formula.root.parts
        self._tree = tree
        self._item = item
        self._known: list[bool | None] = [None] * len(formula.checks)
        self._errors: dict[int, Exception] = {}
        self._values: list[bool | Exception] = []
        """What iterating gives: a result, or the error to raise at that point."""
        self._properties: dict[str, Any] = {}

    def __iter__(self) -> Iterator[bool]:
        position = 0
        while position < len(self._values) or self._settle_next():
            value = self._values[position]
            if isinstance(value, Exception):
                raise value  # its result is missing, so the answer would be a guess
            yield value
            position += 1

    def __bool__(self) -> NoReturn:
        msg = "pass the results to all() or any() to get one answer"
        raise TypeError(msg)

    def explain(self) -> Explanation:
        """Run the checks that have not run yet, and show what each one returned.

        A check does not run if a check it relies on did not pass. Errors are
        shown, not raised.
        """
        while (i := self._next(whole_groups=True)) is not None:
            self._run(i)
        return self._describe()

    def __str__(self) -> str:
        return str(self._describe())

    def __repr__(self) -> str:
        # Short, because pytest adds it to the message of `assert all(results), ...`.
        counts = Counter(part.status for part in self._describe().parts)
        found = ", ".join(f"{count} {status}" for status, count in counts.items())
        return f"<results of {self._name}: {found or 'no checks'}>"

    def _describe(self) -> Explanation:
        def describe(node: Node) -> Explanation:
            return Explanation(
                name_of(node.predicate),
                node.value(self._known),
                self._errors.get(node.position),
                tuple(describe(part) for part in node.parts),
            )

        parts = tuple(describe(part) for part in self._formula.root.parts)
        return Explanation(self._name, None, parts=parts)

    def _settle_next(self) -> bool:
        """Run checks until one more result can be handed out."""
        settled = len(self._values)
        while len(self._values) == settled:
            i = self._next()
            if i is None:
                return False
            self._run(i)
        return True

    def _run(self, i: int) -> None:
        part = self._formula.top_part[i]
        was_open = part.value(self._known) is None
        try:
            result = passes(self._formula.checks[i], self._item)
        except Exception as error:
            self._errors[i] = error
            if was_open:  # otherwise only `explain` needed it, and it changes no answer
                self._values.append(error)
            return
        self._known[i] = result
        tree = self._tree
        if isinstance(tree, Ask) and tree.check == i:
            self._tree = tree.passed if result else tree.failed
        if was_open and (value := part.value(self._known)) is not None:
            self._values.append(value)

    def _next(self, *, whole_groups: bool = False) -> int | None:
        """The check to run now: as planned, then whatever is left in written order."""
        tree = self._tree
        while isinstance(tree, Split):
            name = tree.test.name
            if name not in self._properties:
                self._properties[name] = tree.test.measure(self._item)
            tree = tree.yes if tree.test(self._properties[name]) else tree.no
        self._tree = tree
        if isinstance(tree, Ask) and self._can_run(tree.check):
            return tree.check
        for part in self._parts:
            for i in part.checks if whole_groups else part.open_checks(self._known):
                if self._can_run(i):
                    return i
        return None

    def _can_run(self, i: int) -> bool:
        return (
            self._known[i] is None
            and i not in self._errors
            and self._formula.is_ready(i, self._known)
        )


class Checks:
    """Several checks. Call it with an input to get their results, for `all` or `any`.

    Calling it does not run anything yet. It does not depend on the input, so define it once
    and use it everywhere, also from several threads.
    """

    def __init__(self, parts: Sequence[Predicate], name: str | None = None) -> None:
        self.parts: tuple[Predicate, ...] = tuple(parts)
        """The checks and groups, in order."""
        self.__name__ = name or "checks"
        self.formula = Formula(self.grouped(all))

    def __call__(self, item: Any) -> Results:
        return Results(self.__name__, self.formula, None, item)

    def grouped(self, decide: Decide) -> Group:
        return Group(self.parts, decisive=decisive_result(decide), name=self.__name__)

    def __repr__(self) -> str:
        return f"checks({', '.join(describe_part(part) for part in self.parts)})"


def describe_part(part: Predicate) -> str:
    return repr(part) if isinstance(part, Group) else name_of(part)


def checks(*parts: Predicate, name: str | None = None) -> Checks:
    """Define checks once, to use as `all(my_checks(item))` or `any(my_checks(item))`.

    They run one by one, in this order, for as long as `all` or `any` needs more.

    Raises `ValueError` if a check appears twice or comes before one it relies on, and
    `TypeError` if a check is async.

    Args:
        parts: Functions, or groups made with `some` or `every`. A function takes one input,
            and passes if what it returns is true in Python. It must not change anything.
        name: Shown in reports, `"checks"` by default.
    """
    return Checks(parts, name)
