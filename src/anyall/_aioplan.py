"""Choosing which async checks to run together, and which to wait for."""

from __future__ import annotations

import asyncio
import operator
import random
from collections.abc import Callable, Iterable, Iterator, Sequence
from collections.abc import Set as AbstractSet
from contextlib import suppress
from dataclasses import dataclass, replace
from itertools import combinations
from time import perf_counter
from typing import Any, ClassVar, Literal

from anyall._aio import Checks, Results, call, stages_names, stages_text
from anyall._checks import Predicate, cost_of
from anyall._data import Data
from anyall._profile import Comparison
from anyall._report import duration, table
from anyall._results import Decide, decisive_result

MAX_CHECKS = 7
Stages = tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Row:
    """What one input did: the result and duration of each check, run on its own."""

    results: tuple[bool | Exception | None, ...]
    seconds: tuple[float, ...]


@dataclass(frozen=True)
class Option:
    """One way to run the checks, with its means per input.

    Experimental: this can change in any release.
    """

    checks: Checks
    """The checks, run this way."""
    predicted: float
    """Time, from checks that ran one at a time, as if they do not slow each other down."""
    calls: float
    """Number of calls."""
    cost: float
    """Cost, in the unit you gave to `check`."""
    measured: float | None = None
    """Time, from running it like this, or None if it was not timed."""

    @property
    def seconds(self) -> float:
        """The measured time, or else the predicted one."""
        if self.measured is None:
            return self.predicted
        return self.measured

    def data(self) -> dict[str, Any]:
        return {
            "stages": stages_names(self.checks),
            "predicted": self.predicted,
            "measured": self.measured,
            "calls": self.calls,
            "cost": self.cost,
        }


@dataclass(frozen=True)
class Plan(Data):
    """The fastest way to run the checks within the limits, and the alternatives.

    Experimental: this can change in any release.

    Print it for the report.
    """

    kind: ClassVar[str] = "aio.plan"

    decide: Literal["all", "any"]
    """What the results are passed to."""
    before: Option
    """The way you wrote the checks."""
    after: Option
    """The suggested way."""
    options: tuple[Option, ...]
    """The ways that were considered, from the fewest calls (or lowest cost) to the least time."""
    samples: int
    """Number of inputs that the figures are based on."""

    @property
    def best(self) -> Checks:
        """The same checks, run in the suggested way."""
        return self.after.checks

    @property
    def saving(self) -> float:
        """Share of the current time that the plan avoids."""
        before = self.before.seconds
        return 1 - self.after.seconds / before if before else 0.0

    def _content(self) -> dict[str, Any]:
        return {
            "name": self.before.checks.__name__,
            "decide": self.decide,
            "samples": self.samples,
            "saving": self.saving,
            "before": self.before.data(),
            "after": self.after.data(),
            "options": [option.data() for option in self.options],
        }

    def __str__(self) -> str:
        paid = any(option.cost for option in (self.before, *self.options))
        rows = [("mean per input", "measured", "predicted", "calls", *(("cost",) if paid else ()))]
        for label, option in (
            ("current", self.before),
            *((stages_text(option.checks.stages), option) for option in self.options),
        ):
            mark = "* " if option.checks is self.after.checks else "  "
            cost = (f"{option.cost:.4g}",) if paid else ()
            timed = option.measured
            rows.append(
                (
                    mark + label,
                    "-" if timed is None else duration(timed),
                    duration(option.predicted),
                    f"{option.calls:.2f}",
                    *cost,
                )
            )
        name = self.before.checks.__name__
        return "\n".join(
            [
                f"{name}: {self.saving:.0%} less time, checked on {self.samples:,} samples",
                "",
                *table(rows),
                "",
                f"suggested: {self.best!r}",
            ]
        )


async def plan(
    decide: Decide,
    checks: Checks,
    samples: Iterable[Any],
    *,
    calls: float | None = None,
    cost: float | None = None,
    parallel: int | None = None,
    clients: int = 1,
    trials: int = 5,
    gain: float = 0.05,
) -> Plan:
    """Measure the checks and find the fastest way to run them within your limits.

    Experimental: this can change in any release.

    Running checks together saves waiting, but starts calls that turn out not to
    be needed. `calls`, `cost` and `parallel` limit that.

    First every check runs on every sample, one at a time, to predict how long each
    way would take. A busy service can turn out slower than that, so the best
    ways are then run for real on half of the samples.

    Raises `ValueError` with fewer than two samples, with more than seven checks, or if
    nothing fits the limits.

    Args:
        decide: The builtin `all` or `any`, like the one of `aio` that you use.
        checks: The checks to plan.
        samples: Inputs that look like those in production.
        calls: The most calls per input, on average.
        cost: The highest cost per input, on average.
        parallel: The most checks at the same time.
        clients: How many inputs to handle at the same time while timing.
        trials: How many ways to run for real. 0 saves those calls and trusts the prediction.
        gain: How much faster a new way has to be, as a share.
    """
    ways = Ways(decide, checks)
    decisive = ways.decisive
    rng = random.Random(0)
    items = list(samples)
    rng.shuffle(items)
    rows = [await record(checks, item, rng) for item in items]
    learned, held_out = rows[::2], rows[1::2]
    if not held_out:
        msg = "a plan takes at least two samples"
        raise ValueError(msg)

    current = ways.option(ways.written, held_out)
    options = [ways.option(way, held_out) for way in ways.search(learned, parallel)]

    def fits(o: Option) -> bool:
        return (calls is None or o.calls <= calls) and (cost is None or o.cost <= cost)

    within = [o for o in options if fits(o)]
    if not within:
        fewest = min(options, key=lambda o: (o.cost, o.calls))
        msg = (
            f"no way to stay within the limits; the least is {fewest.calls:.2f} calls "
            f"and a cost of {fewest.cost:.4g} per input"
        )
        raise ValueError(msg)
    if trials:
        chosen_to_time = _spread(within, trials)

        async def timed(o: Option) -> Option:
            seconds = await _mean_seconds(decisive, o.checks, items[1::2], clients)
            return replace(o, measured=seconds)

        current = await timed(current)
        options = [await timed(o) if o in chosen_to_time else o for o in options]
        within = [o for o in options if o.measured is not None]
    chosen = min(within, key=lambda o: o.seconds)
    current_fits = fits(current) and (
        parallel is None or all(len(stage) <= parallel for stage in ways.written)
    )
    if current_fits and chosen.seconds > current.seconds * (1 - gain):
        chosen = current
    return Plan("any" if decisive else "all", current, chosen, tuple(options), len(held_out))


class Ways:
    """The ways to run some checks, and what each would have done on recorded inputs."""

    def __init__(self, decide: Decide, checks: Checks) -> None:
        self.decisive = decisive_result(decide)
        if len(checks.checks) > MAX_CHECKS:
            msg = f"this handles up to {MAX_CHECKS} checks"
            raise ValueError(msg)
        if self.decisive and any(checks.needs(check) for check in checks.checks):
            msg = "any stops when a check passes, so none can rely on another passing"
            raise ValueError(msg)
        self.checks = checks
        position = {check: i for i, check in enumerate(checks.checks)}
        self.written: Stages = tuple(tuple(position[c] for c in s) for s in checks.stages)
        self._needs = [{position[n] for n in checks.needs(check)} for check in checks.checks]

    def option(self, stages: Stages, rows: Sequence[Row]) -> Option:
        """This way to run the checks, with its means on the recorded inputs."""
        seconds, runs = _replay(stages, rows, self.decisive)
        costs = [n * cost_of(c) for n, c in zip(runs, self.checks.checks, strict=True)]
        return Option(self.as_checks(stages), seconds, sum(runs), sum(costs))

    def as_checks(self, stages: Stages) -> Checks:
        if stages == self.written:
            return self.checks
        every = self.checks.checks
        return Checks([tuple(every[i] for i in s) for s in stages], self.checks.__name__)

    def search(self, rows: Sequence[Row], parallel: int | None) -> list[Stages]:
        """Every way that no other beats on both time and cost, from cheap to fast."""
        prices = [cost_of(check) for check in self.checks.checks]
        if not any(prices):
            prices = [1.0] * len(prices)  # then the number of calls counts
        most = parallel or len(prices)
        return _options(rows, self._needs, prices, self.written, self.decisive, most)

    def raises_more(self, stages: Stages, rows: Sequence[Row]) -> bool:
        """Whether this raises an error on an input where the written way does not."""
        return any(
            _raises(stages, row, self.decisive) and not _raises(self.written, row, self.decisive)
            for row in rows
        )


def _spread(options: Sequence[Option], count: int) -> list[Option]:
    """Some of the options, from the fewest calls to the fastest prediction."""
    if len(options) <= count:
        return list(options)
    if count == 1:
        return [options[-1]]
    return [options[round(i * (len(options) - 1) / (count - 1))] for i in range(count)]


async def record(checks: Checks, item: Any, rng: random.Random) -> Row:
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
    count = len(rows) or 1
    return total / count, [n / count for n in runs]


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
    needs: Sequence[AbstractSet[int]],
    prices: Sequence[float],
    written: Stages,
    decisive: bool,
    parallel: int,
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
            for stage in _subsets(ready, parallel):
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


def _undominated(found: Iterable[tuple[float, float, Stages]]) -> list[tuple[float, float, Stages]]:
    """From cheap to fast, leaving out what costs more without being faster."""
    kept: list[tuple[float, float, Stages]] = []
    for candidate in sorted(found, key=operator.itemgetter(1, 0, 2)):
        if not kept or candidate[0] < kept[-1][0] * 0.99:
            kept.append(candidate)
    return kept


async def compare(
    decide: Decide,
    current: Callable[[Any], Results],
    other: Callable[[Any], Results],
    samples: Iterable[Any],
    *,
    clients: int = 1,
) -> Comparison:
    """Time two versions as they run in production.

    Experimental: this can change in any release.

    Each input goes to only one of the two. A check that raises an error is timed like
    any other. Raises `ValueError` with fewer than two inputs.

    Args:
        decide: The builtin `all` or `any`, like the one of `aio` that you use.
        current: The version you have, as `aio.Checks` or `aio.TunedChecks`.
        other: The version to compare it with.
        samples: Inputs that look like those in production.
        clients: How many inputs are handled at the same time, to see what happens when the
            service is busy.
    """
    decisive = decisive_result(decide)
    items = list(samples)
    before, after = items[::2], items[1::2]
    if not after:
        msg = "a comparison takes at least two inputs"
        raise ValueError(msg)

    return Comparison(
        await _mean_seconds(decisive, current, before, clients),
        await _mean_seconds(decisive, other, after, clients),
    )


async def _mean_seconds(
    decisive: bool,
    checks: Callable[[Any], Results],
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
                await checks(item).decide(decisive)
            spent += perf_counter() - start

    await asyncio.gather(*(client() for _ in range(clients)))
    return spent / len(items)
