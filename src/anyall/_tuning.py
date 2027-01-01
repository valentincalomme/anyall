"""Checks that keep measuring themselves and change their own order."""

from __future__ import annotations

import logging
import random
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import takewhile
from threading import Lock
from time import monotonic, perf_counter
from typing import Any, ClassVar, Literal

from anyall._checks import cost_of, passes
from anyall._data import Data
from anyall._formula import Node
from anyall._plan import Usage
from anyall._profile import (
    DECIDED,
    RAISED,
    SKIPPED,
    UNDECIDED,
    Profile,
    Recording,
    shuffled,
)
from anyall._report import duration
from anyall._results import Checks, Decide, Results

logger = logging.getLogger("anyall")

MIN_SAMPLES = 50
"""Explored inputs needed before the order may change."""

ESTIMATE_EVERY = 10
"""Explored inputs between two estimates of what exploring costs."""

MAX_RATE = 0.1
"""Highest share of inputs to explore, even if exploring adds almost nothing."""

MAX_EXACT_CHECKS = 7
"""Above this many checks a heuristic picks the order, as the search delays an input."""


def exploring_rate(explore: float, usual: float, extra: float) -> float:
    """The share of inputs to explore, if that adds `extra` to what they usually take."""
    allowed = explore * usual / extra if extra > 0 else MAX_RATE
    return min(allowed, MAX_RATE) if explore else 0.0


@dataclass(frozen=True)
class Observation:
    """The result, time and cost of every check on one explored input."""

    at: float
    results: tuple[int, ...]
    seconds: tuple[float, ...]
    costs: tuple[float, ...]


@dataclass(frozen=True)
class TuningInfo(Data):
    """What self-tuning has done so far. Print it for a summary.

    Experimental: this can change in any release.
    """

    kind: ClassVar[str] = "tuning"

    inputs: int
    """Inputs seen."""
    explored: int
    """How many of them were explored."""
    changes: int
    """How often the order changed."""
    rate: float
    """Share of inputs that is explored now."""
    extra: float
    """What exploring adds, as a share of what the checks take without it."""
    profile: Profile
    """The statistics that are kept now. Its `best` is the order in use."""
    minimise: Literal["time", "cost"]
    """What tuning saves."""
    before: Usage
    """The written order, on the explored inputs that are kept."""
    after: Usage
    """The order in use, on the same inputs."""

    def _content(self) -> dict[str, Any]:
        profile, recording = self.profile, self.profile.recording
        return {
            "name": recording.group.__name__,
            "decide": "any" if recording.group.decisive else "all",
            "minimise": self.minimise,
            "inputs": self.inputs,
            "explored": self.explored,
            "changes": self.changes,
            "rate": self.rate,
            "extra": self.extra,
            "samples": recording.samples,
            "written": recording.names(range(len(profile.order))),
            "order": recording.names(profile.order),
            "before": self.before.data(),
            "after": self.after.data(),
            **recording.data(),
        }

    def __str__(self) -> str:
        profile = self.profile
        if self.minimise == "time":
            written, in_use = self.before.seconds, self.after.seconds
        else:
            written, in_use = self.before.cost, self.after.cost

        def amount(value: float) -> str:
            return duration(value) if self.minimise == "time" else f"cost {value:.4g}"

        return "\n".join(
            [
                (
                    f"{self.inputs:,} inputs, {self.explored:,} explored "
                    f"(now {self.rate:.1%}, adding {self.extra:.1%})"
                ),
                f"written order  {amount(written)}",
                (
                    f"order in use   {amount(in_use)}  "
                    f"({self.changes} changes, {profile.recording.samples} explored inputs kept)"
                ),
                "",
                f"in use: {profile.best!r}",
            ]
        )


class TunedResults(Results):
    """Results in the order that is in use, with the same answer as the written order."""

    def __init__(self, tuned: TunedChecks, item: Any, *, explore: bool) -> None:
        checks = tuned.checks
        super().__init__(checks.__name__, checks.formula, None, item)
        self._tuned = tuned
        self._order = tuned.order
        self._parts = tuple(self._formula.root.parts[p] for p in self._order)
        self._explore = explore

    def _settle_next(self) -> bool:
        if self._explore:
            self._explore = False
            if not any(value is not None for value in self._known):
                self._explore_all()
                return bool(self._values)
        return super()._settle_next()

    def _run(self, i: int) -> None:
        position = len(self._values)
        super()._run(i)
        if i in self._errors and len(self._values) > position:
            # The written order may have stopped at an earlier check, and so never
            # have raised this. Run those checks to give the answer it would give.
            self._values.insert(position, self._as_written(self._formula.top_part[i], i))

    def _as_written(self, failing: Node, i: int) -> bool | Exception:
        """What the written order gives, if check i in this part raised an error."""
        decisive = self._tuned.decisive
        for part in takewhile(lambda part: part is not failing, self._formula.root.parts):
            while part.value(self._known) is None:
                if error := next((self._errors[j] for j in part.checks if j in self._errors), None):
                    return error
                # One can always run: what it relies on comes earlier, and so has passed by now.
                super()._run(next(j for j in part.open_checks(self._known) if self._can_run(j)))
            if part.value(self._known) is decisive:
                return decisive
        return self._errors[i]

    def _explore_all(self) -> None:
        """Run every check, in random order, and hand the observation to the tuner."""
        tuned, parts = self._tuned, self._formula.root.parts
        results = [SKIPPED] * len(parts)
        seconds = [0.0] * len(parts)
        costs = [0.0] * len(parts)
        for p in shuffled(tuned.needs, tuned.random):
            if all(results[q] == UNDECIDED for q in tuned.needs[p]):
                results[p], seconds[p], costs[p] = self._observe(parts[p])
        self._errors = dict(sorted(self._errors.items()))
        for p in self._order:
            if results[p] == RAISED:
                if DECIDED in results[:p]:
                    self._values.append(tuned.decisive)
                else:
                    self._values.append(next(iter(self._errors.values())))
                break
            if results[p] != SKIPPED:
                self._values.append((results[p] == DECIDED) is tuned.decisive)
        tuned.learn(Observation(monotonic(), tuple(results), tuple(seconds), tuple(costs)))

    def _observe(self, part: Node) -> tuple[int, float, float]:
        seconds = cost = 0.0
        while (value := part.value(self._known)) is None:
            i = next(i for i in part.open_checks(self._known) if self._can_run(i))
            predicate = self._formula.checks[i]
            start = perf_counter()
            try:
                self._known[i] = passes(predicate, self._item)
            except Exception as error:
                self._errors[i] = error
            seconds += perf_counter() - start
            cost += cost_of(predicate)
            if i in self._errors:
                return RAISED, seconds, cost
        return (DECIDED if value is self._tuned.decisive else UNDECIDED), seconds, cost


class TunedChecks:
    """Checks that change their own order. Call it with an input, like `Checks`.

    Experimental: this can change in any release.

    Create it once and keep it, because it holds the statistics. It can be used from
    several threads.
    """

    def __init__(
        self,
        decide: Decide,
        checks: Checks,
        *,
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
        self.checks = checks
        self.__name__ = checks.__name__
        self.minimise = minimise
        self.random = random.Random()
        self._group = checks.grouped(decide)
        if minimise == "cost" and not any(cost_of(c) for c in checks.formula.checks):
            msg = 'no check has a cost; set one with @check(cost=...), or use "time"'
            raise ValueError(msg)
        self.decisive = self._group.decisive
        self.needs = Recording(self._group).needs
        self._explore = explore
        self._ttl = ttl
        self._gain = gain
        self._observed: deque[Observation] = deque(maxlen=window)
        self._search_every = max(1, window // 10)
        self._lock = Lock()
        self._start_over()

    def _start_over(self) -> None:
        self.order = tuple(range(len(self._group.checks)))
        """Positions of the checks, in the order that is in use."""
        self._observed.clear()
        self._rate = min(self._explore, MAX_RATE)
        self._extra = 0.0
        self._learning = 0.0
        """Seconds spent on statistics and searches, which count as exploring too."""
        self._inputs = self._explored = self._changes = 0

    def __call__(self, item: Any) -> TunedResults:
        self._inputs += 1
        return TunedResults(self, item, explore=self.random.random() < self._rate)

    def reset(self) -> None:
        """Forget all statistics and go back to the written order."""
        with self._lock:
            self._start_over()

    def info(self) -> TuningInfo:
        """What it has done so far, and the statistics it keeps now."""
        with self._lock:
            self._drop_expired()
            times, costs = self._recording("time"), self._recording("cost")

            def usage(order: Sequence[int]) -> Usage:
                return Usage(
                    times.mean_seconds(order), costs.mean_seconds(order), times.runs(order)
                )

            return TuningInfo(
                inputs=self._inputs,
                explored=self._explored,
                changes=self._changes,
                rate=self._rate,
                extra=self._rate * self._extra,
                profile=Profile(times, self.order),
                minimise=self.minimise,
                before=usage(range(len(self.order))),
                after=usage(self.order),
            )

    def learn(self, observation: Observation) -> None:
        start = perf_counter()
        with self._lock:
            self._observed.append(observation)
            self._explored += 1
            self._drop_expired()
            if self._explored % self._search_every == 0 and len(self._observed) >= MIN_SAMPLES:
                self._choose_order()
            if self._explored % ESTIMATE_EVERY == 0:
                self._limit_exploring()
            self._learning += perf_counter() - start

    def _drop_expired(self) -> None:
        if self._ttl is not None:
            oldest = monotonic() - self._ttl
            while self._observed and self._observed[0].at < oldest:
                self._observed.popleft()

    def _recording(self, what: Literal["time", "cost"]) -> Recording:
        """What was observed, with either the seconds or the costs of the checks."""
        recording = Recording(self._group)
        for o in self._observed:
            recording.add(o.results, o.seconds if what == "time" else o.costs)
        return recording

    def _spent(self, observation: Observation) -> tuple[float, ...]:
        return observation.seconds if self.minimise == "time" else observation.costs

    def _choose_order(self) -> None:
        recording = self._recording(self.minimise)
        order = recording.best_order(max_exact=MAX_EXACT_CHECKS)
        now, then = recording.total_seconds(self.order), recording.total_seconds(order)
        if then < now * (1 - self._gain) or recording.raises_more(self.order):
            self.order = order
            self._changes += 1
            logger.info("%s now runs as %r", self.__name__, Profile(recording, order).best)

    def _limit_exploring(self) -> None:
        """Explore as often as the allowed extra time or cost permits."""
        usual = sum(self._spent_without_exploring(o) for o in self._observed)
        extra = sum(sum(self._spent(o)) for o in self._observed) - usual
        if self.minimise == "time":
            extra += len(self._observed) * self._learning / self._explored
        self._extra = extra / usual if usual else 0.0
        self._rate = exploring_rate(self._explore, usual, extra)

    def _spent_without_exploring(self, observation: Observation) -> float:
        spent, each = 0.0, self._spent(observation)
        for p in self.order:
            spent += each[p]
            if observation.results[p] != UNDECIDED:
                break
        return spent

    def __repr__(self) -> str:
        parts: Sequence[Any] = self._group.checks
        return f"tune({Checks([parts[p] for p in self.order])!r})"


def tune(
    decide: Decide,
    checks: Checks,
    *,
    explore: float = 0.02,
    window: int = 200,
    ttl: float | None = None,
    gain: float = 0.05,
    minimise: Literal["time", "cost"] = "time",
) -> TunedChecks:
    """Let checks measure themselves in use, and change their own order.

    Experimental: this can change in any release.

    Most inputs run as usual and are not measured. A few are explored: every
    check runs, in random order, so that later checks are observed too.

    Raises `ValueError` if an argument is out of range, or if you minimise cost and no
    check has one.

    Args:
        decide: The builtin `all` or `any`, whichever you pass the results to.
        checks: The checks to tune.
        explore: What exploring may add, as a share of the usual time or cost. 0 turns it
            off.
        window: How many explored inputs to remember, at least 50.
        ttl: Forget explored inputs after this many seconds.
        gain: How much better a new order has to be, as a share.
        minimise: What to save, `"time"` or `"cost"`.
    """
    return TunedChecks(
        decide,
        checks,
        explore=explore,
        window=window,
        ttl=ttl,
        gain=gain,
        minimise=minimise,
    )
