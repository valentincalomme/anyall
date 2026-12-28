"""Choosing which async checks to run together, and which to wait for."""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable, Iterable, Iterator, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from itertools import combinations
from time import perf_counter
from typing import Any, Literal

from predicate_profiler._async import (
    AsyncChecks,
    AsyncResults,
    async_all,
    async_any,
    call,
    stages_text,
)
from predicate_profiler._checks import Predicate, cost_of, name_of
from predicate_profiler._data import Data
from predicate_profiler._profile import Comparison
from predicate_profiler._report import duration, table
from predicate_profiler._results import Decide, decisive_result

MAX_CHECKS = 7
Stages = tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Row:
    """What one input did: the result and duration of each check, run on its own."""

    results: tuple[bool | Exception | None, ...]
    seconds: tuple[float, ...]


@dataclass(frozen=True)
class Option:
    """One way to run the checks, with its means per input."""

    checks: AsyncChecks
    predicted_seconds: float
    """From checks that ran one at a time, as if they do not slow each other down."""
    calls: float
    cost: float
    measured_seconds: float | None = None
    """From running it like this, or None if it was not timed."""

    @property
    def seconds(self) -> float:
        """The measured time, or else the predicted one."""
        if self.measured_seconds is None:
            return self.predicted_seconds
        return self.measured_seconds

    def as_data(self) -> dict[str, Any]:
        return {
            "stages": [[name_of(check) for check in stage] for stage in self.checks.stages],
            "predicted_seconds": self.predicted_seconds,
            "measured_seconds": self.measured_seconds,
            "calls": self.calls,
            "cost": self.cost,
        }


@dataclass(frozen=True)
class AsyncPlan(Data):
    """The fastest way to run the checks within the limits, and the alternatives."""

    kind = "async_plan"

    decide: Literal["all", "any"]

    current: Option
    chosen: Option
    options: tuple[Option, ...]
    """From the fewest calls (or lowest cost) to the least time."""
    samples: int

    @property
    def best(self) -> AsyncChecks:
        """The same checks, run in the suggested way."""
        return self.chosen.checks

    @property
    def saving(self) -> float:
        """Share of the current time that the plan avoids."""
        before = self.current.seconds
        return 1 - self.chosen.seconds / before if before else 0.0

    def _content(self) -> dict[str, Any]:
        return {
            "name": self.current.checks.__name__,
            "decide": self.decide,
            "samples": self.samples,
            "saving": self.saving,
            "current": self.current.as_data(),
            "chosen": self.chosen.as_data(),
            "options": [option.as_data() for option in self.options],
        }

    def __str__(self) -> str:
        paid = any(option.cost for option in (self.current, *self.options))
        rows = [("mean per input", "measured", "predicted", "calls", *(("cost",) if paid else ()))]
        for label, option in (
            ("current", self.current),
            *((stages_text(option.checks.stages), option) for option in self.options),
        ):
            mark = "* " if option.checks is self.chosen.checks else "  "
            cost = (f"{option.cost:.4g}",) if paid else ()
            timed = option.measured_seconds
            rows.append(
                (
                    mark + label,
                    "-" if timed is None else duration(timed),
                    duration(option.predicted_seconds),
                    f"{option.calls:.2f}",
                    *cost,
                )
            )
        name = self.current.checks.__name__
        return "\n".join(
            [
                f"{name}: {self.saving:.0%} less time, checked on {self.samples:,} samples",
                "",
                *table(rows),
                "",
                f"suggested: {self.best!r}",
            ]
        )


async def async_plan(
    decide: Decide,
    checks: AsyncChecks,
    samples: Iterable[Any],
    *,
    max_calls: float | None = None,
    max_cost: float | None = None,
    max_together: int | None = None,
    clients: int = 1,
    timed_options: int = 5,
    min_gain: float = 0.05,
) -> AsyncPlan:
    """Measure the checks and find the fastest way to run them within your limits.

    Running checks together saves waiting, but starts calls that turn out not to
    be needed. `max_calls` and `max_cost` limit the mean number of calls and the
    mean cost per input. `max_together` limits how many run at once.

    First every check runs on every sample, one at a time, to predict how long each
    way would take. A busy service can turn out slower than that, so the best
    `timed_options` are then run for real on half of the samples, with `clients`
    inputs at the same time. Set it to 0 to save those calls and trust the prediction.
    """
    decisive = decisive_result(decide)
    if len(checks.checks) > MAX_CHECKS:
        raise ValueError(f"async_plan handles up to {MAX_CHECKS} checks")
    if decisive and any(checks.needs(check) for check in checks.checks):
        raise ValueError("any stops when a check passes, so none can rely on another passing")
    rng = random.Random(0)
    items = list(samples)
    rng.shuffle(items)
    rows = [await _record(checks, item, rng) for item in items]
    if len(rows) < 2:
        raise ValueError("a plan takes at least two samples")
    learned, held_out = rows[::2], rows[1::2]

    position = {check: i for i, check in enumerate(checks.checks)}
    written: Stages = tuple(tuple(position[c] for c in stage) for stage in checks.stages)
    needs = [{position[n] for n in checks.needs(check)} for check in checks.checks]
    prices = [cost_of(check) for check in checks.checks]
    by_cost = any(prices)

    def option(stages: Stages) -> Option:
        seconds, runs = _replay(stages, held_out, decisive)
        return Option(
            checks
            if stages == written
            else AsyncChecks(
                [tuple(checks.checks[i] for i in stage) for stage in stages], checks.__name__
            ),
            seconds,
            sum(runs),
            sum(n * price for n, price in zip(runs, prices, strict=True)),
        )

    current = option(written)
    found = _options(
        learned,
        needs,
        prices if by_cost else [1.0] * len(prices),
        written,
        decisive,
        max_together or len(prices),
    )
    options = [option(stages) for stages in found]

    def fits(o: Option) -> bool:
        return (max_calls is None or o.calls <= max_calls) and (
            max_cost is None or o.cost <= max_cost
        )

    within = [o for o in options if fits(o)]
    if not within:
        fewest = min(options, key=lambda o: (o.cost, o.calls))
        raise ValueError(
            f"no way to stay within the limits; the least is {fewest.calls:.2f} calls "
            f"and a cost of {fewest.cost:.4g} per input"
        )
    if timed_options:
        answer = async_any if decisive else async_all
        chosen_to_time = _spread(within, timed_options)

        async def timed(o: Option) -> Option:
            seconds = await _mean_seconds(answer, o.checks, items[1::2], clients)
            return replace(o, measured_seconds=seconds)

        current = await timed(current)
        options = [await timed(o) if o in chosen_to_time else o for o in options]
        within = [o for o in options if o.measured_seconds is not None]
    chosen = min(within, key=lambda o: o.seconds)
    current_fits = fits(current) and (
        max_together is None or all(len(stage) <= max_together for stage in written)
    )
    if current_fits and chosen.seconds > current.seconds * (1 - min_gain):
        chosen = current
    return AsyncPlan("any" if decisive else "all", current, chosen, tuple(options), len(held_out))


def _spread(options: Sequence[Option], count: int) -> list[Option]:
    """Some of the options, from the fewest calls to the fastest prediction."""
    if len(options) <= count:
        return list(options)
    if count == 1:
        return [options[-1]]
    return [options[round(i * (len(options) - 1) / (count - 1))] for i in range(count)]


async def _record(checks: AsyncChecks, item: Any, rng: random.Random) -> Row:
    results: dict[Predicate, bool | Exception] = {}
    seconds: dict[Predicate, float] = {}
    waiting = list(checks.checks)
    while ready := [c for c in waiting if all(results.get(n) is True for n in checks.needs(c))]:
        check = rng.choice(ready)
        waiting.remove(check)
        start = perf_counter()
        try:
            results[check] = await call(check, item)
        except Exception as error:
            results[check] = error
        seconds[check] = perf_counter() - start
    return Row(
        tuple(results.get(check) for check in checks.checks),
        tuple(seconds.get(check, 0.0) for check in checks.checks),
    )


def _stage_seconds(stage: Sequence[int], row: Row, decisive: bool) -> tuple[float, bool]:
    """How long checks take together, and whether that settles the answer."""
    ending = [
        row.seconds[i]
        for i in stage
        if row.results[i] is decisive or isinstance(row.results[i], Exception)
    ]
    return (min(ending), True) if ending else (max(row.seconds[i] for i in stage), False)


def _replay(stages: Stages, rows: Sequence[Row], decisive: bool) -> tuple[float, list[float]]:
    """Mean seconds, and mean number of runs of each check."""
    total, runs = 0.0, [0] * sum(len(stage) for stage in stages)
    for row in rows:
        for stage in stages:
            for i in stage:
                runs[i] += 1
            seconds, settled = _stage_seconds(stage, row, decisive)
            total += seconds
            if settled:
                break
    return total / len(rows), [n / len(rows) for n in runs]


def _raises(stages: Stages, row: Row, decisive: bool) -> bool:
    for stage in stages:
        results = [row.results[i] for i in stage]
        if any(isinstance(result, Exception) for result in results):
            return True
        if decisive in results:
            return False
    return False


def _options(
    rows: Sequence[Row],
    needs: Sequence[set[int]],
    prices: Sequence[float],
    written: Stages,
    decisive: bool,
    max_together: int,
) -> list[Stages]:
    """Every way to run the checks that no other way beats on both time and price.

    Like the search for one order, it builds up sets of checks that have run. Only
    now several can be added at once, and each set keeps several candidates.
    """
    everything = frozenset(range(len(prices)))
    allowed_to_raise = {id(row) for row in rows if _raises(written, row, decisive)}
    best: dict[frozenset[int], list[tuple[float, float, Stages]]] = {frozenset(): [(0.0, 0.0, ())]}
    for size in range(len(everything)):
        for done in [d for d in best if len(d) == size]:
            left = [
                row
                for row in rows
                if all(
                    isinstance(row.results[i], bool) and row.results[i] is not decisive
                    for i in done
                )
            ]
            ready = [i for i in sorted(everything - done) if needs[i] <= done]
            for stage in _subsets(ready, max_together):
                if any(
                    isinstance(row.results[i], Exception) and id(row) not in allowed_to_raise
                    for row in left
                    for i in stage
                ):
                    continue
                seconds = sum(_stage_seconds(stage, row, decisive)[0] for row in left)
                price = len(left) * sum(prices[i] for i in stage)
                best.setdefault(done | set(stage), []).extend(
                    (s + seconds, p + price, (*stages, stage)) for s, p, stages in best[done]
                )
        for done in [d for d in best if len(d) == size + 1]:
            best[done] = _undominated(best[done])
    return [stages for _, _, stages in best.get(everything, [(0.0, 0.0, written)])]


def _subsets(items: Sequence[int], largest: int) -> Iterator[tuple[int, ...]]:
    for size in range(1, min(len(items), largest) + 1):
        yield from combinations(items, size)


def _undominated(found: list[tuple[float, float, Stages]]) -> list[tuple[float, float, Stages]]:
    """From cheap to fast, leaving out what costs more without being faster."""
    kept: list[tuple[float, float, Stages]] = []
    for candidate in sorted(found, key=lambda f: (f[1], f[0], f[2])):
        if not kept or candidate[0] < kept[-1][0] * 0.99:
            kept.append(candidate)
    return kept


async def async_compare(
    decide: Decide,
    current: AsyncChecks,
    other: AsyncChecks,
    samples: Iterable[Any],
    *,
    clients: int = 1,
) -> Comparison:
    """Time two versions as they run in production.

    Each input goes to only one of the two. `clients` is how many inputs are
    handled at the same time, to see what happens when the service is busy.
    """
    answer = async_any if decisive_result(decide) else async_all
    items = list(samples)
    if len(items) < 2:
        raise ValueError("a comparison takes at least two inputs")

    return Comparison(
        await _mean_seconds(answer, current, items[::2], clients),
        await _mean_seconds(answer, other, items[1::2], clients),
    )


async def _mean_seconds(
    answer: Callable[[AsyncResults], Awaitable[bool]],
    checks: AsyncChecks,
    items: Sequence[Any],
    clients: int,
) -> float:
    """Mean time per input while handling several inputs at once. Errors are part of it."""
    spent, queue = 0.0, iter(items)

    async def client() -> None:
        nonlocal spent
        for item in queue:
            start = perf_counter()
            with suppress(Exception):
                await answer(checks(item))
            spent += perf_counter() - start

    await asyncio.gather(*(client() for _ in range(clients)))
    return spent / len(items)
