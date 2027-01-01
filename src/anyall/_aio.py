"""Checks that wait for something else, run one by one or together."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from itertools import chain
from typing import Any, NoReturn

from anyall._checks import Predicate, dependencies_of, name_of
from anyall._results import Explanation, describe_part


@dataclass(frozen=True)
class Together:
    """Checks that run at the same time."""

    checks: tuple[Predicate, ...]


def together(*checks: Predicate) -> Together:
    """Run these checks at the same time, inside `aio.checks`.

    Experimental: this can change in any release.

    Args:
        checks: Functions, of which some are async.
    """
    return Together(checks)


class Checks:
    """Several checks, of which some are async. Call it with an input to get results.

    Experimental: this can change in any release.
    """

    def __init__(self, stages: Iterable[Iterable[Predicate]], name: str | None = None) -> None:
        self.stages: tuple[tuple[Predicate, ...], ...] = tuple(map(tuple, stages))
        """The checks, as groups that run after each other."""
        self.__name__ = name or "checks"
        self.checks: tuple[Predicate, ...] = tuple(chain.from_iterable(self.stages))
        """All checks, in order."""
        if len(set(self.checks)) != len(self.checks):
            msg = "the same check appears twice"
            raise ValueError(msg)
        self._needs: dict[Predicate, set[Predicate]] = {}
        earlier: set[Predicate] = set()
        for stage in self.stages:
            for check in stage:
                needs = dependencies_of(check) & set(self.checks)
                if too_late := needs - earlier:
                    names = ", ".join(sorted(name_of(p) for p in too_late))
                    msg = f"{name_of(check)} must come after {names}"
                    raise ValueError(msg)
                self._needs[check] = needs
            earlier |= set(stage)

    def __call__(self, item: Any) -> Results:
        return Results(self, item)

    def needs(self, check: Predicate) -> set[Predicate]:
        """The checks in here that have to pass before this one may run."""
        return self._needs[check]

    def __repr__(self) -> str:
        parts = []
        for stage in self.stages:
            names = ", ".join(describe_part(check) for check in stage)
            parts.append(names if len(stage) == 1 else f"aio.together({names})")
        return f"aio.checks({', '.join(parts)})"


def checks(*parts: Predicate | Together, name: str | None = None) -> Checks:
    """Define checks of which some are async, for `aio.all` and `aio.any`.

    Experimental: this can change in any release.

    They run one by one in this order, except for those inside `together(...)`.

    Args:
        parts: Functions, of which some are async, or what `aio.together` returns.
        name: Shown in reports, `"checks"` by default.
    """
    stages = [part.checks if isinstance(part, Together) else (part,) for part in parts]
    return Checks([stage for stage in stages if stage], name)


async def call(check: Predicate, item: Any) -> bool:
    """The result of a check, async or not."""
    result = check(item)
    return bool(await result if inspect.isawaitable(result) else result)


class Results:
    """The results for one input. Pass it to `aio.all` or `aio.any`.

    Experimental: this can change in any release.

    No check that finished runs twice, so `explain` only adds what is missing.
    """

    def __init__(self, checks: Checks, item: Any) -> None:
        self._checks = checks
        self._item = item
        self._known: dict[Predicate, bool] = {}
        self._errors: dict[Predicate, Exception] = {}

    async def decide(self, decisive: bool) -> bool:
        """Run checks until one returns `decisive`. The others are cancelled."""
        for stage in self._checks.stages:
            if not self._is_settled_by(stage, decisive):
                await self._run([c for c in stage if self._can_run(c)], decisive)
            if self._is_settled_by(stage, decisive):
                return decisive
        return not decisive

    async def explain(self) -> Explanation:
        """Run the checks that have no result yet, and show what each one returned.

        A check does not run if a check it relies on did not pass. Errors are
        shown, not raised.
        """
        for stage in self._checks.stages:
            todo = [check for check in stage if self._can_run(check)]
            found = await asyncio.gather(
                *(call(check, self._item) for check in todo), return_exceptions=True
            )
            for check, result in zip(todo, found, strict=True):
                if isinstance(result, Exception):
                    self._errors[check] = result
                elif isinstance(result, BaseException):
                    raise result
                else:
                    self._known[check] = result
        parts = tuple(
            Explanation(describe_part(c), self._known.get(c), self._errors.get(c))
            for c in self._checks.checks
        )
        return Explanation(self._checks.__name__, None, parts=parts)

    def __bool__(self) -> NoReturn:
        msg = "pass the results to aio.all() or aio.any() to get one answer"
        raise TypeError(msg)

    def _is_settled_by(self, stage: Collection[Predicate], decisive: bool) -> bool:
        """Whether these checks give the answer.

        Raises the error of a check if they do not, as the answer would be a guess.
        It ignores later checks, which `explain` may have run already: explaining
        must not change the answer.
        """
        if any(self._known.get(check) is decisive for check in stage):
            return True
        for check in stage:
            if check in self._errors:
                raise self._errors[check]
        return False

    def _can_run(self, check: Predicate) -> bool:
        return (
            check not in self._known
            and check not in self._errors
            and all(self._known.get(need) for need in self._checks.needs(check))
        )

    async def _run(self, todo: Collection[Predicate], decisive: bool) -> None:
        if len(todo) == 1:
            (check,) = todo
            try:
                self._known[check] = await call(check, self._item)
            except Exception as error:
                self._errors[check] = error
            return
        tasks = {asyncio.ensure_future(call(check, self._item)): check for check in todo}
        waiting = set(tasks)
        try:
            while waiting:
                done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    try:
                        self._known[tasks[task]] = task.result()
                    except Exception as error:
                        self._errors[tasks[task]] = error
                if decisive in self._known.values() or self._errors:
                    return
        finally:
            for task in waiting:
                task.cancel()
            await asyncio.gather(*waiting, return_exceptions=True)


def stages_text(stages: Iterable[Iterable[Predicate]]) -> str:
    """A short way to show an option: `a, then b + c`."""
    return ", then ".join(" + ".join(name_of(check) for check in stage) for stage in stages)


def stages_names(checks: Checks) -> list[list[str]]:
    return [[name_of(check) for check in stage] for stage in checks.stages]
