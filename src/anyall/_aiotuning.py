"""Async checks that keep measuring themselves, and change how they run."""

from __future__ import annotations

import asyncio
import logging
import random
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from statistics import fmean
from time import monotonic, perf_counter
from typing import Any, Literal

from anyall._aio import Checks, Results, stages_names
from anyall._aioplan import Option, Row, Stages, Ways, record
from anyall._checks import cost_of
from anyall._data import Data
from anyall._report import duration
from anyall._results import Decide, Explanation
from anyall._tuning import ESTIMATE_EVERY, MAX_RATE, MIN_SAMPLES, exploring_rate

logger = logging.getLogger("anyall")

BLOCK = 50
"""Inputs in a row that a trial runs one way, before it runs as many the other way.

Taking turns per input would be unfair. A way that keeps the service busy slows
down the other one too, and then does not look slower.
"""

TRIAL = 100
"""Inputs to time for each of the two ways in a trial."""


@dataclass(frozen=True)
class TuningInfo(Data):
    """What self-tuning has done so far. Print it for a summary.

    Experimental: this can change in any release.
    """

    kind = "aio.tuning"

    decide: Literal["all", "any"]
    minimise: Literal["time", "cost"]
    inputs: int
    explored: int
    changes: int
    """How often it started to run the checks in another way."""
    rate: float
    """Share of inputs that is explored now."""
    extra: float
    """What exploring adds, as a share of what the checks take without it."""
    samples: int
    """Explored inputs that are kept now."""
    before: Option
    """The way you wrote them, on the explored inputs that are kept."""
    after: Option
    """The way in use, on the same inputs, and as timed on recent ones."""
    trying: Checks | None
    """The way that is being compared with the one in use, if any."""

    @property
    def best(self) -> Checks:
        """The checks, run in the way that is in use."""
        return self.after.checks

    def _content(self) -> dict[str, Any]:
        return {
            "name": self.before.checks.__name__,
            "decide": self.decide,
            "minimise": self.minimise,
            "inputs": self.inputs,
            "explored": self.explored,
            "changes": self.changes,
            "rate": self.rate,
            "extra": self.extra,
            "samples": self.samples,
            "before": self.before.data(),
            "after": self.after.data(),
            "trying": None if self.trying is None else stages_names(self.trying),
        }

    def __str__(self) -> str:
        def line(label: str, option: Option) -> str:
            amount = f"{duration(option.predicted)} predicted, {option.calls:.2f} calls"
            if option.measured is not None:
                amount = f"{duration(option.measured)} measured, {amount}"
            return f"{label}  {amount}" + (f", cost {option.cost:.4g}" if option.cost else "")

        lines = [
            f"{self.inputs:,} inputs, {self.explored:,} explored "
            f"(now {self.rate:.1%}, adding {self.extra:.1%})",
            line("as written", self.before),
            line("in use    ", self.after)
            + f"  ({self.changes} changes, {self.samples} explored inputs kept)",
            "",
            f"in use: {self.best!r}",
        ]
        if self.trying is not None:
            lines.append(f"trying: {self.trying!r}")
        return "\n".join(lines)


@dataclass(eq=False)
class Trial:
    """Two ways to run the checks that take turns, each for a number of inputs in a row."""

    ways: tuple[Stages, Stages]
    """The one in use, and the one that may replace it."""
    started: int = 0
    seconds: tuple[list[float], list[float]] = field(default_factory=lambda: ([], []))

    def next_turn(self) -> int:
        self.started += 1
        return (self.started - 1) // BLOCK % 2

    @property
    def done(self) -> bool:
        return min(map(len, self.seconds)) >= TRIAL


class TunedResults(Results):
    """Results in the way that is in use, with the same answer as the written way."""

    def __init__(self, tuned: TunedChecks, item: Any, *, explore: bool):
        self._trial = None if explore else tuned.trial
        self._turn = self._trial.next_turn() if self._trial else 0
        way = self._trial.ways[self._turn] if self._trial else tuned.way
        super().__init__(tuned.ways.as_checks(way), item)
        self._way = way
        self._tuned = tuned
        self._explore = explore

    async def decide(self, decisive: bool) -> bool:
        tuned, fresh = self._tuned, not self._known and not self._errors
        if decisive is not tuned.ways.decisive:
            raise ValueError(f"these checks were tuned for aio.{'any' if not decisive else 'all'}")
        if self._explore and fresh:
            row = await record(tuned.ways.checks, self._item, tuned.random)
            for check, result in zip(tuned.ways.checks.checks, row.results, strict=True):
                if isinstance(result, Exception):
                    self._errors[check] = result
                elif result is not None:
                    self._known[check] = result
            await tuned.learn(row)
            return await super().decide(decisive)
        start = perf_counter()
        try:
            return await self._decide_as_written(decisive)
        finally:
            finished = decisive in self._known.values() or self._errors or self._all_known()
            if fresh and finished:
                tuned.timed(self._way, perf_counter() - start, self._trial, self._turn)

    async def _decide_as_written(self, decisive: bool) -> bool:
        try:
            return await super().decide(decisive)
        except Exception:
            # The written way may have stopped earlier, and so never have raised
            # this. Run those checks to give the answer it would give.
            for stage in self._tuned.ways.checks.stages:
                if not self._errors.keys() & set(stage):
                    await self._run([c for c in stage if self._can_run(c)], decisive)
                self._raise_error_in(stage, decisive)
                if decisive in self._known.values():
                    return decisive
            raise

    def _all_known(self) -> bool:
        return len(self._known) == len(self._checks.checks)

    async def explain(self) -> Explanation:
        self._checks = self._tuned.ways.checks  # to show them in the written order
        return await super().explain()


class TunedChecks:
    """Async checks that change how they run. Call it with an input, like `aio.Checks`.

    Experimental: this can change in any release.
    """

    def __init__(
        self,
        decide: Decide,
        checks: Checks,
        *,
        calls: float | None,
        parallel: int | None,
        explore: float,
        window: int,
        ttl: float | None,
        gain: float,
        minimise: Literal["time", "cost"],
    ):
        if not 0 <= explore <= 1:
            raise ValueError("explore must be from 0 to 1")
        if window < MIN_SAMPLES:
            raise ValueError(f"window must be at least {MIN_SAMPLES}")
        if minimise not in ("time", "cost"):
            raise ValueError('minimise must be "time" or "cost"')
        if minimise == "cost" and not any(cost_of(c) for c in checks.checks):
            raise ValueError('no check has a cost; set one with @check(cost=...), or use "time"')
        self.ways = Ways(decide, checks)
        self.__name__ = checks.__name__
        self.random = random.Random()
        self._minimise = minimise
        self._calls = calls
        self._parallel = parallel or max(map(len, checks.stages), default=1)
        self._explore = explore
        self._window = window
        self._ttl = ttl
        self._gain = gain
        self._observed: deque[tuple[float, Row]] = deque(maxlen=window)
        self.reset()

    def reset(self) -> None:
        """Forget all statistics and go back to the way you wrote the checks."""
        self._observed.clear()
        self._rate = min(self._explore, MAX_RATE)
        self._extra = 0.0
        self._learning = 0.0
        self._inputs = self._explored = self._changes = 0
        self._searching = False
        self._start = object()
        self._use(self.ways.written)

    def _use(self, way: Stages) -> None:
        self.way = way
        """The way in use, as positions of the checks."""
        self.trial: Trial | None = None
        self._recent: deque[float] = deque(maxlen=TRIAL)
        """How long recent inputs took."""
        self._rejected: dict[Stages, int] = {}
        """Ways that lost a trial, and how many inputs were explored by then."""
        self._pause = max(1, self._window // 10)
        self._search_at = self._explored + self._pause

    def __call__(self, item: Any) -> TunedResults:
        self._inputs += 1
        return TunedResults(self, item, explore=self.random.random() < self._rate)

    def info(self) -> TuningInfo:
        """What it has done so far, and what it knows now."""
        rows = self._rows()
        measured = fmean(self._recent) if self._recent else None
        return TuningInfo(
            decide="any" if self.ways.decisive else "all",
            minimise=self._minimise,
            inputs=self._inputs,
            explored=self._explored,
            changes=self._changes,
            rate=self._rate,
            extra=self._rate * self._extra,
            samples=len(rows),
            before=self.ways.option(self.ways.written, rows),
            after=replace(self.ways.option(self.way, rows), measured=measured),
            trying=self.ways.as_checks(self.trial.ways[1]) if self.trial else None,
        )

    def _rows(self) -> list[Row]:
        if self._ttl is not None:
            oldest = monotonic() - self._ttl
            while self._observed and self._observed[0][0] < oldest:
                self._observed.popleft()
        return [row for _, row in self._observed]

    async def learn(self, row: Row) -> None:
        """Remember an explored input, and now and then look for a better way."""
        self._observed.append((monotonic(), row))
        self._explored += 1
        rows = self._rows()
        if self._explored % ESTIMATE_EVERY == 0:
            self._limit_exploring(rows)
        due = self._explored >= self._search_at and len(rows) >= MIN_SAMPLES
        if not due or self._searching or self.trial:
            return
        self._searching, start = True, self._start
        began = perf_counter()
        try:
            # With many checks this takes a while, and other inputs should not wait for it.
            found = await asyncio.to_thread(self.ways.search, rows, self._parallel)
        finally:
            if start is self._start:  # not if it was reset meanwhile
                self._searching = False
        if start is self._start:
            self._learning += perf_counter() - began
            self._search_at = self._explored + self._pause
            self._consider(found, rows)

    def _consider(self, found: Sequence[Stages], rows: Sequence[Row]) -> None:
        """Pick the most promising way, and try it out if its time is a prediction."""

        def fits(option: Option) -> bool:
            return self._calls is None or option.calls <= self._calls

        def amount(option: Option) -> float:
            return option.seconds if self._minimise == "time" else option.cost

        now = self.ways.option(self.way, rows)
        if self._recent:
            now = replace(now, measured=fmean(self._recent))
        others = {way: self.ways.option(way, rows) for way in found if way != self.way}
        allowed = {way: option for way, option in others.items() if fits(option)}
        if not fits(now) or self.ways.raises_more(self.way, rows):
            # Not an improvement but a repair, so there is nothing to compare.
            if allowed or others:
                fewest = min(others, key=lambda way: others[way].calls)
                self._change_to(min(allowed, key=lambda way: amount(allowed[way]), default=fewest))
            return
        better = sorted(
            (amount(option), way)
            for way, option in allowed.items()
            if amount(option) < amount(now) * (1 - self._gain)
            and self._explored - self._rejected.get(way, -self._window) >= self._window
        )
        if not better:
            return
        if self._minimise == "cost":
            self._change_to(better[0][1])
        else:
            # If the best prediction was wrong, its neighbours probably are too.
            way = self.random.choice(better)[1] if self._rejected else better[0][1]
            self.trial = Trial((self.way, way))

    def _change_to(self, way: Stages) -> None:
        self._use(way)
        self._changes += 1
        logger.info("%s now runs as %r", self.__name__, self.ways.as_checks(way))

    def timed(self, way: Stages, seconds: float, trial: Trial | None, turn: int) -> None:
        """Remember how long an input took that was not explored."""
        if way == self.way:
            self._recent.append(seconds)
        if trial is None or trial is not self.trial:
            return
        trial.seconds[turn].append(seconds)
        if not trial.done:
            return
        now, then = map(fmean, trial.seconds)
        if then < now * (1 - self._gain):
            self._change_to(trial.ways[1])
            return
        self.trial = None
        self._rejected[trial.ways[1]] = self._explored
        self._pause = min(2 * self._pause, self._window)
        self._search_at = self._explored + self._pause

    def _limit_exploring(self, rows: Sequence[Row]) -> None:
        """Explore as often as the allowed extra time or cost permits."""
        if not rows:
            return
        option = self.ways.option(self.way, rows)
        if self._minimise == "time":
            usual = option.predicted
            extra = fmean(sum(row.seconds) for row in rows) - usual
            extra += self._learning / self._explored
        else:
            usual = option.cost
            costs = [cost_of(check) for check in self.ways.checks.checks]
            ran = [
                [c for c, r in zip(costs, row.results, strict=True) if r is not None]
                for row in rows
            ]
            extra = fmean(map(sum, ran)) - usual
        self._extra = extra / usual if usual else 0.0
        self._rate = exploring_rate(self._explore, usual, extra)

    def __repr__(self) -> str:
        return f"aio.tune({self.ways.as_checks(self.way)!r})"


def tune(
    decide: Decide,
    checks: Checks,
    *,
    calls: float | None = None,
    parallel: int | None = None,
    explore: float = 0.02,
    window: int = 200,
    ttl: float | None = None,
    gain: float = 0.05,
    minimise: Literal["time", "cost"] = "time",
) -> TunedChecks:
    """Let async checks measure themselves in use, and change how they run.

    Experimental: this can change in any release.

    It changes the order, and which checks run together. `parallel` is how many may
    run at once, by default the size of the largest group you wrote with
    `aio.together`. `calls` limits the mean number of calls per input.

    A few inputs are explored: every check runs, one at a time, in random order.
    A way that should be faster according to those is tried on real inputs first,
    in turns with the one in use. It only stays if it really is faster.

    `explore`, `window`, `ttl`, `gain` and `minimise` work as in `anyall.tune`.
    """
    return TunedChecks(
        decide,
        checks,
        calls=calls,
        parallel=parallel,
        explore=explore,
        window=window,
        ttl=ttl,
        gain=gain,
        minimise=minimise,
    )
