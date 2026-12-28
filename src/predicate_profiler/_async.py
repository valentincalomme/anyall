"""Checks that wait for something else, run one by one or together."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, NoReturn

from predicate_profiler._checks import Predicate, dependencies_of, name_of
from predicate_profiler._results import Explanation, describe_part


@dataclass(frozen=True)
class Together:
    """Checks that run at the same time."""

    checks: tuple[Predicate, ...]


def together(*checks: Predicate) -> Together:
    """Run these checks at the same time, inside `async_checks`."""
    return Together(checks)


class AsyncChecks:
    """Several checks, of which some are async. Call it with an input to get results."""

    def __init__(self, stages: Iterable[tuple[Predicate, ...]], name: str | None = None):
        self.stages = tuple(stages)
        self.__name__ = name or "checks"
        self.checks = tuple(check for stage in self.stages for check in stage)
        if len(set(self.checks)) != len(self.checks):
            raise ValueError("the same check appears twice")
        self._needs: dict[Predicate, set[Predicate]] = {}
        earlier: set[Predicate] = set()
        for stage in self.stages:
            for check in stage:
                needs = dependencies_of(check) & set(self.checks)
                if too_late := needs - earlier:
                    names = ", ".join(sorted(name_of(p) for p in too_late))
                    raise ValueError(f"{name_of(check)} must come after {names}")
                self._needs[check] = needs
            earlier |= set(stage)

    def __call__(self, item: Any) -> AsyncResults:
        return AsyncResults(self, item)

    def needs(self, check: Predicate) -> set[Predicate]:
        """The checks in here that have to pass before this one may run."""
        return self._needs[check]

    def __repr__(self) -> str:
        parts = []
        for stage in self.stages:
            names = ", ".join(describe_part(check) for check in stage)
            parts.append(names if len(stage) == 1 else f"together({names})")
        return f"async_checks({', '.join(parts)})"


def async_checks(*parts: Predicate | Together, name: str | None = None) -> AsyncChecks:
    """Define checks of which some are async, for `async_all` and `async_any`.

    They run one by one in this order, except for those inside `together(...)`.
    """
    stages = [part.checks if isinstance(part, Together) else (part,) for part in parts]
    return AsyncChecks([stage for stage in stages if stage], name)


async def call(check: Predicate, item: Any) -> bool:
    """The result of a check, async or not."""
    result = check(item)
    return bool(await result if inspect.isawaitable(result) else result)


class AsyncResults:
    """The results for one input. Pass it to `async_all` or `async_any`.

    No check that finished runs twice, so `explain` only adds what is missing.
    """

    def __init__(self, checks: AsyncChecks, item: Any):
        self._checks = checks
        self._item = item
        self._known: dict[Predicate, bool] = {}
        self._errors: dict[Predicate, Exception] = {}

    async def decide(self, decisive: bool) -> bool:
        """Run checks until one returns `decisive`. The others are cancelled."""
        for stage in self._checks.stages:
            if decisive in self._known.values():
                break
            await self._run([c for c in stage if self._can_run(c)], decisive)
        if decisive in self._known.values():
            return decisive
        for error in self._errors.values():
            raise error  # its result is missing, so the answer would be a guess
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
        raise TypeError("pass the results to async_all() or async_any() to get one answer")

    def _can_run(self, check: Predicate) -> bool:
        return (
            check not in self._known
            and check not in self._errors
            and all(self._known.get(need) for need in self._checks.needs(check))
        )

    async def _run(self, todo: Collection[Predicate], decisive: bool) -> None:
        if len(todo) == 1:
            (check,) = todo
            self._known[check] = await call(check, self._item)
            return
        tasks = {asyncio.ensure_future(call(check, self._item)): check for check in todo}
        waiting = set(tasks)
        try:
            while waiting:
                done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
                errors = []
                for task in done:
                    if (error := task.exception()) is not None:
                        errors.append(error)
                    else:
                        self._known[tasks[task]] = task.result()
                if decisive in self._known.values():
                    return
                if errors:
                    raise errors[0]
        finally:
            for task in waiting:
                task.cancel()
            await asyncio.gather(*waiting, return_exceptions=True)


async def async_all(results: AsyncResults) -> bool:
    """Like `all`: stop at the first check that fails, and cancel those still running."""
    return await results.decide(False)


async def async_any(results: AsyncResults) -> bool:
    """Like `any`: stop at the first check that passes, and cancel those still running."""
    return await results.decide(True)


def stages_text(stages: Sequence[tuple[Predicate, ...]]) -> str:
    """A short way to show an option: `a, then b + c`."""
    return ", then ".join(" + ".join(name_of(check) for check in stage) for stage in stages)
