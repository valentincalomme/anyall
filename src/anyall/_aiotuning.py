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
from typing import Any, ClassVar, Literal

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

PAUSE = 1000
"""Fewest inputs between two trials."""

MOVED = 1.5
"""How many times slower or faster things have to be before old statistics are dropped."""


def moved(before: float, after: float) -> bool:
    return max(before, after) > MOVED * min(before, after)


@dataclass(frozen=True)
class TuningInfo(Data):
    """What self-tuning has done so far. Print it for a summary.

    Experimental: this can change in any release.
    """

    kind: ClassVar[str] = "aio.tuning"

    decide: Literal["all", "any"]
    """What the results are passed to."""
    minimise: Literal["time", "cost"]
    """What tuning saves."""
    inputs: int
    """Inputs seen."""
    explored: int
    """How many of them were explored."""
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
            (
                f"{self.inputs:,} inputs, {self.explored:,} explored "
                f"(now {self.rate:.1%}, adding {self.extra:.1%})"
            ),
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
    seconds: tuple[list[float], list[float]] = field(default_factory=lambda: ([], []))
    inputs: list[int] = field(default_factory=lambda: [0, 0])
    _turn: int = 1
    _left: int = 0
    _unfair: int = 0

    def next_turn(self, running: int) -> tuple[int, bool]:
        """Which way comes next, and whether its time counts.

        After a change of turns, the inputs that are still running went the other
        way. The first ones, as many as that, do not count.
        """
        if not self._left:
            self._turn = 1 - self._turn
            self._unfair = running
            self._left = BLOCK + running
        self._left -= 1
        self._unfair -= 1
        self.inputs[self._turn] += 1
        return self._turn, self._unfair < 0

    @property
    def done(self) -> bool:
        return min(map(len, self.seconds)) >= TRIAL


class TunedResults(Results):
    """Results in the way that is in use, with the same answer as the written way."""

    def __init__(self, tuned: TunedChecks, item: Any, *, explore: bool) -> None:
        self._trial = None if explore else tuned.trial
        self._turn, self._counts = (
            self._trial.next_turn(tuned.running) if self._trial else (0, True)
        )
        way = self._trial.ways[self._turn] if self._trial else tuned.way
        super().__init__(tuned.ways.as_checks(way), item)
        self._way = way
        self._tuned = tuned
        self._explore = explore

    async def decide(self, decisive: bool) -> bool:
        tuned, fresh = self._tuned, not self._known and not self._errors
        if decisive is not tuned.ways.decisive:
            msg = f"these checks were tuned for aio.{'any' if not decisive else 'all'}"
            raise ValueError(msg)
        if self._explore and fresh:
            row = await record(tuned.ways.checks, self._item, tuned.random)
            for check, result in zip(tuned.ways.checks.checks, row.results, strict=True):
                if isinstance(result, Exception):
                    self._errors[check] = result
                elif result is not None:
                    self._known[check] = result
            await tuned.learn(row)
            return await self._decide_as_written(decisive)
        start = perf_counter()
        tuned.running += 1
        try:
            return await self._decide_as_written(decisive)
        finally:
            tuned.running -= 1
            finished = decisive in self._known.values() or self._errors or self._all_known()
            if fresh and finished and self._counts:
                tuned.timed(self._way, perf_counter() - start, self._trial, self._turn)

    async def _decide_as_written(self, decisive: bool) -> bool:
        try:
            return await super().decide(decisive)
        except Exception:
            # The written way may have stopped earlier, and so never have raised
            # this. Run those checks to give the answer it would give.
            # One of the stages has the check that raised, so this never gets past the last.
            stages = iter(self._tuned.ways.checks.stages)
            settled = False
            while not settled:
                stage = next(stages)
                for check in stage:
                    if self._can_run(check) and decisive not in map(self._known.get, stage):
                        await self._run([check], decisive)
                settled = self._is_settled_by(stage, decisive)
            return decisive

    def _all_known(self) -> bool:
        return len(self._known) == len(self._checks.checks)

    async def explain(self) -> Explanation:
        in_use, self._checks = self._checks, self._tuned.ways.checks
        try:  # in the written order, to show them that way
            return await super().explain()
        finally:
            self._checks = in_use


class TunedChecks:
    """Async checks that change how they run. Call it with an input, like `aio.Checks`.

    Experimental: this can change in any release.

    Create it once and keep it, because it holds the statistics. Use it from one event loop.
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
    ) -> None:
        if not 0 <= explore <= 1:
            msg = "explore must be from 0 to 1"
            raise ValueError(msg)
        if window < MIN_SAMPLES:
            msg = f"window must be at least {MIN_SAMPLES}"
            raise ValueError(msg)
        if minimise not in {"time", "cost"}:
            msg = 'minimise must be "time" or "cost"'
            raise ValueError(msg)
        if minimise == "cost" and not any(cost_of(c) for c in checks.checks):
            msg = 'no check has a cost; set one with @check(cost=...), or use "time"'
            raise ValueError(msg)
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
        self.running = 0
        """Inputs that wait for their answer now, except the explored ones."""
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
        self._candidates: list[Stages] = []
        """Ways that may be worth a trial."""
        self._use(self.ways.written)

    def _use(self, way: Stages) -> None:
        self.way = way
        """The way in use, as positions of the checks."""
        self.trial: Trial | None = None
        self._recent: deque[float] = deque(maxlen=TRIAL)
        """How long recent inputs took."""
        self._forget_trials()

    def _forget_trials(self) -> None:
        self._timed = 0
        self._normal: float | None = None
        """How long inputs took when this way was new."""
        self._lost: dict[Stages, int] = {}
        """Ways that lost a trial, and how many inputs there were by then."""
        self._next_trial = self._inputs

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
        due = self._explored % max(1, self._window // 10) == 0 and len(rows) >= MIN_SAMPLES
        if not due or self._searching:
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
            self._consider(found, rows)

    def _consider(self, found: Sequence[Stages], rows: Sequence[Row]) -> None:
        """Change to a better way, or pick the ways to try out if time matters.

        A predicted time cannot be trusted. Checks may slow each other down when they
        run together. And if the way in use keeps the service busy, everything is
        slow, so a way with fewer calls looks slower than it would be.
        """

        def fits(option: Option) -> bool:
            return self._calls is None or option.calls <= self._calls

        def amount(way: Stages) -> float:
            return options[way].predicted if self._minimise == "time" else options[way].cost

        options = {way: self.ways.option(way, rows) for way in (*found, self.way)}
        others = [way for way in found if way != self.way and fits(options[way])]
        if not fits(options[self.way]) or self.ways.raises_more(self.way, rows):
            # Not an improvement but a repair, so there is nothing to compare.
            best = min(others, key=amount, default=found[0])
            if best != self.way:
                self._change_to(best)
            return
        better = [w for w in others if amount(w) < amount(self.way) * (1 - self._gain)]
        if self._minimise == "cost":
            if better:
                self._change_to(min(better, key=amount))
            return
        self._candidates = []
        if others:
            # Whatever is predicted, look at both extremes: the fastest if the service
            # is not busy, and the one with the fewest calls if it is.
            self._candidates = [others[-1], others[0]]
            if better:
                self._candidates = [min(better, key=amount), others[0], self.random.choice(better)]
        self._try_next()

    def _try_next(self) -> None:
        """Start a trial with the candidate that was not tried for the longest time."""
        candidates = [way for way in self._candidates if way != self.way]
        if candidates and self.trial is None and self._inputs >= self._next_trial:
            self.trial = Trial((self.way, min(candidates, key=lambda w: self._lost.get(w, -1))))

    def _change_to(self, way: Stages) -> None:
        self._use(way)
        self._changes += 1
        logger.info("%s now runs as %r", self.__name__, self.ways.as_checks(way))

    def timed(self, way: Stages, seconds: float, trial: Trial | None, turn: int) -> None:
        """Remember how long an input took that was not explored."""
        if self._minimise == "cost":
            return
        if way == self.way:
            self._recent.append(seconds)
            self._timed += 1
            if self._timed % TRIAL == 0:
                self._compare_with_normal(fmean(self._recent))
        if trial is not None and trial is self.trial:
            trial.seconds[turn].append(seconds)
            if trial.done:
                self._decide(trial)
        self._try_next()

    def _compare_with_normal(self, now: float) -> None:
        if self._normal is None:
            self._normal = now
        elif moved(self._normal, now):
            # Something changed, so old statistics no longer predict anything.
            self._observed.clear()
            self._forget_trials()

    def _decide(self, trial: Trial) -> None:
        now, then = map(fmean, trial.seconds)
        if then < now * (1 - self._gain):
            self._change_to(trial.ways[1])
            return
        self.trial = None
        self._lost[trial.ways[1]] = self._inputs
        # Wait until the time that this took is within what exploring may add.
        added = (then - now) * trial.inputs[1]
        pause = added / (self._explore * now) if self._explore and now else 0
        self._next_trial = self._inputs + max(PAUSE, round(pause))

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

    It changes the order, and which checks run together.

    A few inputs are explored: every check runs, one at a time, in random order.
    A way that should be faster according to those is tried on real inputs first,
    in turns with the one in use. It only stays if it really is faster.

    Raises `ValueError` if an argument is out of range, with more than seven checks, or if
    you minimise cost and no check has one.

    Args:
        decide: The builtin `all` or `any`, like the one of `aio` that you use.
        checks: The checks to tune.
        calls: The most calls per input, on average.
        parallel: The most checks at the same time, by default the size of the largest group
            you wrote with `aio.together`.
        explore: What exploring may add, as a share of the usual time or cost. Trials that
            are lost may add as much again. 0 turns both off.
        window: How many explored inputs to remember, at least 50.
        ttl: Forget explored inputs after this many seconds.
        gain: How much faster or cheaper a new way has to be, as a share.
        minimise: What to save, `"time"` or `"cost"`.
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
