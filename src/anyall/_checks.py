"""Defining checks and combining them. This is all that runs in production."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from types import FunctionType
from typing import Any, Literal, TypeVar, overload

Predicate = Callable[[Any], Any]
F = TypeVar("F", bound=Predicate)

_AFTER = "__check_after__"
_COST = "__check_cost__"


@overload
def check(func: F, /) -> F: ...
@overload
def check(
    *, after: Predicate | Iterable[Predicate] = (), cost: float = 0.0
) -> Callable[[F], F]: ...
def check(
    func: F | None = None,
    /,
    *,
    after: Predicate | Iterable[Predicate] = (),
    cost: float = 0.0,
) -> F | Callable[[F], F]:
    """Add details to a check, as `@check` or `@check(after=..., cost=...)`.

    The function is returned unchanged, so calling it costs nothing extra. A check that
    needs neither detail works without the decorator.

    Args:
        func: The check, filled in by Python when you write `@check`.
        after: One check, or several, that must have passed before this one may run.
        cost: What one call costs, in any unit you like, such as the price of an API call.
            Plans can minimise it instead of time. `cost` is experimental, and can change
            in any release.
    """
    dependencies = (after,) if callable(after) else tuple(after)

    def mark(function: F) -> F:
        setattr(function, _AFTER, dependencies)
        setattr(function, _COST, cost)
        return function

    return mark if func is None else mark(func)


def name_of(predicate: Predicate) -> str:
    """How results show a check. For a lambda, that is where it was written."""
    name = getattr(predicate, "__name__", None) or repr(predicate)
    if name == "<lambda>" and isinstance(predicate, FunctionType):
        code = predicate.__code__
        return f"<lambda> at {Path(code.co_filename).name}:{code.co_firstlineno}"
    return name


def passes(predicate: Predicate, item: Any) -> bool:
    """Run a check that is not async, and say if it passed."""
    result = predicate(item)
    if result is True or result is False:  # skips the slower test below for most checks
        return result
    if inspect.isawaitable(result):
        # It always counts as true, so a check that nobody waited for would seem to pass.
        # `Group` refuses async functions, but cannot tell that a lambda returns a coroutine.
        if inspect.iscoroutine(result):
            result.close()
        msg = f"{name_of(predicate)} is async; use aio.checks"
        raise TypeError(msg)
    return bool(result)


def cost_of(predicate: Predicate) -> float:
    return float(getattr(predicate, _COST, 0.0))


def dependencies_of(predicate: Predicate) -> set[Predicate]:
    """Everything that has to run before this check, directly or indirectly."""
    found: set[Predicate] = set()
    todo = [predicate]
    while todo:
        current = todo.pop()
        direct = set(getattr(current, _AFTER, ()))
        if isinstance(current, Group):
            # A group needs whatever its checks need from outside the group.
            for member in current.checks:
                direct |= dependencies_of(member) - set(current.checks)
        todo.extend(direct - found)
        found |= direct
    return found


class Group:
    """Checks that count as one check, to nest inside others.

    Call it with an input to get `True` or `False`. It stops as soon as the answer is known.
    """

    def __init__(self, checks: Sequence[Predicate], *, decisive: bool, name: str | None) -> None:
        if len(set(checks)) != len(checks):
            msg = "the same check appears twice"
            raise ValueError(msg)
        for predicate in checks:
            if inspect.iscoroutinefunction(predicate):
                # Its result would be a coroutine, which always counts as a pass.
                msg = f"{name_of(predicate)} is async; use aio.checks"
                raise TypeError(msg)
        for position, predicate in enumerate(checks):
            too_late = dependencies_of(predicate) & set(checks[position:])
            if too_late:
                names = ", ".join(sorted(name_of(p) for p in too_late))
                msg = f"{name_of(predicate)} must come after {names}"
                raise ValueError(msg)
            if decisive and (never := dependencies_of(predicate) & set(checks)):
                names = ", ".join(sorted(name_of(p) for p in never))
                msg = f"{name_of(predicate)} would never run: any stops as soon as {names} passes"
                raise ValueError(msg)
        self.checks: tuple[Predicate, ...] = tuple(checks)
        """Its parts, in order."""
        self.decisive = decisive
        """The result that settles the outcome: False for every, True for some."""
        self.kind: Literal["some", "every"] = "some" if decisive else "every"
        """`"some"` or `"every"`."""
        self.__name__ = name or self.kind

    def __call__(self, item: Any) -> bool:
        decisive = self.decisive
        for predicate in self.checks:
            if passes(predicate, item) is decisive:
                return decisive
        return not decisive

    def __repr__(self) -> str:
        parts = [repr(p) if isinstance(p, Group) else name_of(p) for p in self.checks]
        return f"{self.kind}({', '.join(parts)})"


def every(*checks: Predicate, name: str | None = None) -> Group:
    """One check that passes if every part passes. Use it inside `checks` or `some`.

    Args:
        checks: The parts, in the order to run them. They can be groups too.
        name: Shown in reports, `"every"` by default.
    """
    return Group(checks, decisive=False, name=name)


def some(*checks: Predicate, name: str | None = None) -> Group:
    """One check that passes if any part passes. Use it inside `checks` or `every`.

    Args:
        checks: The parts, in the order to run them. They can be groups too.
        name: Shown in reports, `"some"` by default.
    """
    return Group(checks, decisive=True, name=name)
