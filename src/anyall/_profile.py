"""Measuring checks on sample inputs and working out their best order."""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import asdict, dataclass
from time import perf_counter
from typing import Any, ClassVar

from anyall._checks import Group, dependencies_of, name_of, passes
from anyall._data import Data, Status
from anyall._report import duration, table
from anyall._results import Checks, Decide, decisive_result

UNDECIDED, DECIDED, RAISED, SKIPPED = range(4)

MAX_EXACT_CHECKS = 14
"""Up to this many checks every allowed order is considered; above it, a heuristic."""


@dataclass(frozen=True)
class CheckStats:
    """What was measured for one check, over the inputs it ran on.

    A check settles the answer if it fails with `all`, or passes with `any`.
    """

    name: str
    """Name of the check."""
    runs: int
    """Number of inputs it ran on."""
    seconds: float
    """Total time."""
    decided: int
    """Number of inputs where it settled the answer."""
    raised: int
    """Number of inputs where it raised an error."""

    @property
    def mean(self) -> float:
        """Mean time per run."""
        return self.seconds / self.runs if self.runs else 0.0

    @property
    def rate(self) -> float:
        """Share of runs that settled the answer."""
        return self.decided / self.runs if self.runs else 0.0

    @property
    def rank(self) -> float:
        """Time per settled answer. Lower should run earlier. Infinite if it settled none."""
        return self.seconds / self.decided if self.decided else float("inf")


OVERHEAD = 5e-6
"""Seconds per input that `checks` adds to a plain expression, for a few checks.

`benchmarks/overhead.py` measures it. It only decides whether the report gives a warning.
"""

MAX_RELATIONS = 5
"""How many relations the report shows."""


@dataclass(frozen=True)
class Relation:
    """How the result of one check changes what to expect of another."""

    check: str
    """The check it is about."""
    given: str
    """The check whose result is known."""
    passed: bool
    """Whether that check passed."""
    fails: float
    """Share of inputs that fail `check` when the result of `given` is known."""
    usual: float
    """Share of all inputs that fail `check`, where both checks ran."""
    inputs: int
    """Number of inputs with that result for `given`."""

    def __str__(self) -> str:
        return (
            f"when {self.given} {'passes' if self.passed else 'fails'}, "
            f"{self.check} fails {self.fails:.0%} of the time "
            f"({self.usual:.0%} overall, {self.inputs:,} inputs)"
        )


@dataclass(frozen=True)
class Outcome:
    """Sample inputs on which every check did the same."""

    results: tuple[Status, ...]
    """`"passed"`, `"failed"`, `"error"` or `"skipped"` for each check, in the written order."""
    inputs: int
    """Number of inputs."""
    seconds: tuple[float, ...]
    """Total time of each check on these inputs, in the written order."""


class Recording:
    """The result and duration of every check on every sample input.

    Inputs with the same results are merged. Which inputs reach a check depends
    on the results alone, so total durations per pattern of results are enough
    to replay any order exactly.
    """

    def __init__(self, group: Group) -> None:
        self.group = group
        self.samples = 0
        self.patterns: dict[tuple[int, ...], list[float]] = defaultdict(
            lambda: [0.0] * len(group.checks)
        )
        self.counts: dict[tuple[int, ...], int] = defaultdict(int)
        positions = {predicate: i for i, predicate in enumerate(group.checks)}
        self.needs = [
            {positions[d] for d in dependencies_of(predicate) if d in positions}
            for predicate in group.checks
        ]

    def add(self, results: Sequence[int], seconds: Sequence[float]) -> None:
        key = tuple(results)
        self.samples += 1
        self.counts[key] += 1
        totals = self.patterns[key]
        for i, spent in enumerate(seconds):
            totals[i] += spent

    def total_seconds(self, order: Sequence[int]) -> float:
        """Time the recorded inputs would have taken with the checks in this order."""
        total = 0.0
        for results, seconds in self.patterns.items():
            for i in order:
                total += seconds[i]
                if results[i] != UNDECIDED:
                    break
        return total

    def mean_seconds(self, order: Sequence[int]) -> float:
        return self.total_seconds(order) / self.samples if self.samples else 0.0

    def stats(self) -> list[CheckStats]:
        def count(i: int, *wanted: int) -> int:
            return sum(n for results, n in self.counts.items() if results[i] in wanted)

        return [
            CheckStats(
                name=name_of(predicate),
                runs=count(i, UNDECIDED, DECIDED, RAISED),
                seconds=sum(seconds[i] for seconds in self.patterns.values()),
                decided=count(i, DECIDED),
                raised=count(i, RAISED),
            )
            for i, predicate in enumerate(self.group.checks)
        ]

    def runs(self, order: Sequence[int]) -> tuple[float, ...]:
        """How often each check would have run per input, with the checks in this order."""
        runs = [0] * len(self.group.checks)
        for results, count in self.counts.items():
            for i in order:
                runs[i] += count
                if results[i] != UNDECIDED:
                    break
        return tuple(n / self.samples if self.samples else 0.0 for n in runs)

    def outcomes(self) -> list[Outcome]:
        """Every combination of results that was seen, most common first."""
        decided: Status = "passed" if self.group.decisive else "failed"
        undecided: Status = "failed" if self.group.decisive else "passed"
        status: dict[int, Status] = {
            UNDECIDED: undecided,
            DECIDED: decided,
            RAISED: "error",
            SKIPPED: "skipped",
        }
        return [
            Outcome(tuple(status[r] for r in results), count, tuple(self.patterns[results]))
            for results, count in sorted(self.counts.items(), key=lambda c: (-c[1], c[0]))
        ]

    def data(self) -> dict[str, Any]:
        """The statistics that a profile and self-tuning have in common."""
        outcomes = self.outcomes()

        def count(i: int, status: Status) -> int:
            return sum(o.inputs for o in outcomes if o.results[i] == status)

        return {
            "checks": [
                {
                    "name": s.name,
                    "runs": s.runs,
                    "passed": count(i, "passed"),
                    "failed": count(i, "failed"),
                    "raised": count(i, "error"),
                    "seconds": s.seconds,
                    "mean": s.mean,
                    "rank": s.rank if s.decided else None,
                }
                for i, s in enumerate(self.stats())
            ],
            "relations": [asdict(relation) for relation in self.relations()],
            "outcomes": [
                {"results": list(o.results), "inputs": o.inputs, "seconds": list(o.seconds)}
                for o in outcomes
            ],
        }

    def names(self, order: Iterable[int]) -> list[str]:
        return [name_of(self.group.checks[i]) for i in order]

    def relations(self, *, min_inputs: int = 30, min_change: float = 0.1) -> list[Relation]:
        """Pairs of checks whose results depend on each other, strongest first."""
        fails = DECIDED if not self.group.decisive else UNDECIDED
        checks = self.group.checks
        found = []
        for i, given in enumerate(checks):
            for j, other in enumerate(checks):
                both = {
                    results: count
                    for results, count in self.counts.items()
                    if i != j and {results[i], results[j]} <= {UNDECIDED, DECIDED}
                }
                total = sum(both.values())
                if not total:
                    continue
                usual = sum(n for r, n in both.items() if r[j] == fails) / total
                for passed in (True, False):
                    known = {r: n for r, n in both.items() if (r[i] != fails) is passed}
                    inputs = sum(known.values())
                    if inputs < min_inputs:
                        continue
                    rate = sum(n for r, n in known.items() if r[j] == fails) / inputs
                    if abs(rate - usual) >= min_change:
                        found.append(
                            Relation(name_of(other), name_of(given), passed, rate, usual, inputs)
                        )
        return sorted(found, key=lambda r: -abs(r.fails - r.usual))

    def raises_more(self, order: Sequence[int]) -> bool:
        """Whether this order raises an error on an input where the written one does not."""
        written = range(len(self.group.checks))
        return any(
            self._raises(results, order) and not self._raises(results, written)
            for results in self.patterns
        )

    def best_order(self, *, max_exact: int = MAX_EXACT_CHECKS) -> tuple[int, ...]:
        """The fastest order that respects dependencies and raises no new errors."""
        size = len(self.group.checks)
        written = tuple(range(size))
        raises_today = {results for results in self.patterns if self._raises(results, written)}

        def step(done: AbstractSet[int], i: int) -> tuple[float, int] | None:
            """Time spent and inputs settled by running check i once `done` have run."""
            if not self.needs[i] <= done:
                return None
            spent, settled = 0.0, 0
            for results, seconds in self.patterns.items():
                if any(results[j] != UNDECIDED for j in done):
                    continue
                if results[i] == RAISED and results not in raises_today:
                    return None
                spent += seconds[i]
                if results[i] != UNDECIDED:
                    settled += self.counts[results]
            return spent, settled

        order = _exact(size, step) if size <= max_exact else _greedy(size, step)
        if self.total_seconds(order) >= self.total_seconds(written):
            return written
        return order

    @staticmethod
    def _raises(results: Sequence[int], order: Sequence[int]) -> bool:
        first = next((results[i] for i in order if results[i] != UNDECIDED), UNDECIDED)
        return first == RAISED


Step = Callable[[frozenset[int], int], "tuple[float, int] | None"]
"""What running a check adds after some others, or None if it can't come next.

One always can: the first in the written order that is left. Everything before it has run, so
it has what it needs, and if it raises an error, then the written order raises it too.
"""


def _exact(size: int, step: Step) -> tuple[int, ...]:
    """Cheapest way to have run each set of checks, built up one check at a time.

    The time a check adds depends on which checks ran before it, not on their
    order, so 2^n sets are enough to cover all n! orders.
    """
    layer: dict[frozenset[int], tuple[float, tuple[int, ...]]] = {frozenset(): (0.0, ())}
    for _ in range(size):
        following: dict[frozenset[int], tuple[float, tuple[int, ...]]] = {}
        for done, (cost, order) in layer.items():
            for i in range(size):
                if i in done or (outcome := step(done, i)) is None:
                    continue
                candidate = (cost + outcome[0], (*order, i))
                key = done | {i}
                if key not in following or candidate < following[key]:
                    following[key] = candidate
        layer = following
    return min(layer.values())[1]


def _greedy(size: int, step: Step) -> tuple[int, ...]:
    """Keep picking the check with the least time per input settled."""
    order: tuple[int, ...] = ()
    while len(order) < size:
        done = frozenset(order)
        ranked = (
            (spent / settled if settled else float("inf"), i)
            for i in range(size)
            if i not in done and (outcome := step(done, i)) is not None
            for spent, settled in [outcome]
        )
        order = (*order, min(ranked)[1])
    return order


@dataclass(frozen=True)
class Profile(Data):
    """A suggested order for checks, with the numbers behind it. Print it for the report."""

    kind: ClassVar[str] = "profile"

    recording: Recording
    order: tuple[int, ...]
    """The suggested order, as positions in the written one."""

    @property
    def before(self) -> float:
        """Predicted mean time per input in the written order."""
        return self.recording.mean_seconds(range(len(self.order)))

    @property
    def after(self) -> float:
        """Predicted mean time per input in the suggested order."""
        return self.recording.mean_seconds(self.order)

    @property
    def saving(self) -> float:
        """Share of the current time that the suggested order avoids, from 0 to 1."""
        return 1 - self.after / self.before if self.before else 0.0

    @property
    def stats(self) -> list[CheckStats]:
        """What was observed for each check, in the written order."""
        return self.recording.stats()

    @property
    def relations(self) -> list[Relation]:
        """Pairs of checks whose results depend on each other, strongest first."""
        return self.recording.relations()

    @property
    def outcomes(self) -> list[Outcome]:
        """Every combination of results that was seen, most common first."""
        return self.recording.outcomes()

    @property
    def best(self) -> Checks:
        """The same checks in the suggested order."""
        group = self.recording.group
        return Checks([group.checks[i] for i in self.order], group.__name__)

    def _content(self) -> dict[str, Any]:
        recording = self.recording
        return {
            "name": recording.group.__name__,
            "decide": "any" if recording.group.decisive else "all",
            "samples": recording.samples,
            "written": recording.names(range(len(self.order))),
            "best": recording.names(self.order),
            "before": self.before,
            "after": self.after,
            "saving": self.saving,
            **recording.data(),
        }

    def __str__(self) -> str:
        return _report(self)


def record(group: Group, samples: Iterable[Any]) -> Recording:
    """Run every check on every input and keep the results and durations.

    The checks run in a different order for each input. When checks share work,
    such as a value that the first one to need it computes and caches, a fixed
    order would charge all of it to the same check every time.

    A check is skipped on inputs where a check it relies on settled the outcome,
    because no allowed order would ever run it there.
    """
    recording = Recording(group)
    rng = random.Random(0)
    for item in samples:
        results = [SKIPPED] * len(group.checks)
        seconds = [0.0] * len(group.checks)
        for i in shuffled(recording.needs, rng):
            predicate = group.checks[i]
            if any(results[j] != UNDECIDED for j in recording.needs[i]):
                continue
            start = perf_counter()
            try:
                result = DECIDED if passes(predicate, item) is group.decisive else UNDECIDED
            except Exception:
                result = RAISED
            seconds[i] = perf_counter() - start
            results[i] = result
        recording.add(results, seconds)
    return recording


def shuffled(needs: Sequence[AbstractSet[int]], rng: random.Random) -> list[int]:
    """A random order in which every check comes after the ones it needs."""
    order: list[int] = []
    waiting = list(range(len(needs)))
    while waiting:
        i = rng.choice([i for i in waiting if needs[i] <= set(order)])
        waiting.remove(i)
        order.append(i)
    return order


@dataclass(frozen=True)
class Comparison(Data):
    """Measured mean seconds per input for two versions of the same checks."""

    kind: ClassVar[str] = "comparison"

    before: float
    """Mean time per input of the current version."""
    after: float
    """Mean time per input of the other version."""

    @property
    def saving(self) -> float:
        """Share of the current time that the other version avoids. Negative if slower."""
        return 1 - self.after / self.before if self.before else 0.0

    def _content(self) -> dict[str, Any]:
        return {**asdict(self), "saving": self.saving}

    def __str__(self) -> str:
        change = f"{abs(self.saving):.0%} {'less' if self.saving >= 0 else 'more'} time"
        return f"current  {duration(self.before)}\nother    {duration(self.after)}  ({change})"


def compare(
    decide: Decide,
    current: Callable[[Any], Iterable[object]],
    other: Callable[[Any], Iterable[object]],
    samples: Iterable[Any],
) -> Comparison:
    """Time two versions of the same checks as they run in production, stopping early.

    Each input goes to only one of the two, in turn, so that neither profits
    from work the other has already done for the same input.

    Raises `ValueError` with fewer than two inputs, and any error that a check raises.

    Args:
        decide: The builtin `all` or `any`, whichever you pass the results to.
        current: The version you have, as `Checks`, a `Plan` or `TunedChecks`.
        other: The version to compare it with.
        samples: Inputs that look like those in production.
    """
    decisive_result(decide)  # refuses anything but all and any
    versions = (current, other)
    seconds, runs = [0.0, 0.0], [0, 0]
    for position, item in enumerate(samples):
        turn = position % 2
        start = perf_counter()
        decide(versions[turn](item))
        seconds[turn] += perf_counter() - start
        runs[turn] += 1
    if 0 in runs:
        msg = "a comparison takes at least two inputs"
        raise ValueError(msg)
    return Comparison(seconds[0] / runs[0], seconds[1] / runs[1])


def profile(decide: Decide, checks: Checks, samples: Iterable[Any]) -> Profile:
    """Measure the checks on sample inputs and suggest their fastest order.

    Every check runs, so they must be read-only, and each one that calls a
    database or an API will do so once per sample. A check is only skipped on inputs
    where a check that it relies on settled the answer.

    An error in a check is counted and not raised. The suggested order never raises an
    error on a sample where the written one does not.

    Args:
        decide: The builtin `all` or `any`, whichever you pass the results to. The best
            order for one is often a bad order for the other.
        checks: The checks to measure.
        samples: Inputs that look like those in production.
    """
    recording = record(checks.grouped(decide), samples)
    return Profile(recording, recording.best_order())


def _report(result: Profile) -> str:
    recording, group = result.recording, result.recording.group
    verb = "passes" if group.decisive else "fails"
    stats = recording.stats()
    rows = [("check", "mean", verb, f"time/{verb}")]
    for s in sorted(stats, key=lambda s: s.rank):
        rank = duration(s.rank) if s.decided else "never"
        rows.append((s.name, duration(s.mean), f"{s.rate:.1%}", rank))
    lines = [
        (
            f"{group.__name__}: {len(stats)} checks for {'any' if group.decisive else 'all'}, "
            f"{recording.samples:,} samples"
        ),
        "",
        *table(rows),
        "",
        f"current order  {duration(result.before)}",
    ]
    if result.order == tuple(range(len(stats))):
        lines.append("best order     the current one")
    else:
        lines.append(f"best order     {duration(result.after)}  ({result.saving:.0%} less time)")
        lines += ["", f"suggested: {result.best!r}"]
        if result.before - result.after < OVERHEAD:
            lines.append(
                "note: this saves less than the few microseconds that checks() itself adds; "
                "for checks this quick, plain `and` or `or` is faster"
            )
    if relations := result.relations:
        lines += ["", "related checks"]
        lines += [f"  {relation}" for relation in relations[:MAX_RELATIONS]]
    lines += [
        f"note: {s.name} raised an error on {s.raised:,} of {s.runs:,} inputs"
        for s in stats
        if s.raised
    ]
    return "\n".join(lines)
