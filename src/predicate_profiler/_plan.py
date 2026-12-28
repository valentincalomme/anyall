"""Finding the cheapest tree of checks, which may branch on input properties."""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Literal

from predicate_profiler._checks import Group, cost_of, name_of
from predicate_profiler._data import Data, plain
from predicate_profiler._formula import Formula, Known, learn, names
from predicate_profiler._report import duration, table
from predicate_profiler._results import Checks, Decide, Results, describe_part
from predicate_profiler._tree import Ask, Split, Test, Tree, Unseen

Price = tuple[float, float]
"""What is minimised, then what breaks ties: time and cost, or cost and time."""

MAX_STATES = 30_000


@dataclass
class Row:
    """What was recorded for one sample input."""

    results: list[bool | Exception | None]
    seconds: list[float]
    properties: dict[str, Any] = field(default_factory=dict)
    property_seconds: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Usage:
    """Mean time, cost and number of runs of each check, per input."""

    seconds: float
    cost: float
    runs: tuple[float, ...]


def _record(
    formula: Formula, split_by: Mapping[str, Callable[[Any], Any]], item: Any, rng: random.Random
) -> Row:
    count = len(formula.checks)
    row = Row([None] * count, [0.0] * count)
    for name, measure in split_by.items():
        start = perf_counter()
        row.properties[name] = measure(item)
        row.property_seconds[name] = perf_counter() - start
    known = formula.nothing_known
    waiting = list(range(count))
    while ready := [i for i in waiting if formula.is_ready(i, known)]:
        i = rng.choice(ready)
        waiting.remove(i)
        start = perf_counter()
        try:
            result: bool | Exception = bool(formula.checks[i](item))
        except Exception as error:
            result = error
        row.seconds[i] = perf_counter() - start
        row.results[i] = result
        if isinstance(result, bool):
            known = learn(known, i, result)
    return row


def _candidate_tests(
    rows: Sequence[Row], split_by: Mapping[str, Callable[[Any], Any]]
) -> list[Test]:
    """Quartiles for numbers, the most common values for anything else."""
    tests = []
    for name, measure in split_by.items():
        values = [row.properties[name] for row in rows]
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values):
            ordered = sorted(values)
            cuts = {ordered[len(ordered) * q // 4] for q in (1, 2, 3)} - {ordered[0]}
            tests += [Test(name, measure, True, cut) for cut in sorted(cuts)]
        else:
            counts: dict[Any, int] = defaultdict(int)
            for value in values:
                counts[value] += 1
            common = sorted(counts, key=lambda v: (-counts[v], repr(v)))[:5]
            tests += [
                Test(name, measure, False, v) for v in (common[:1] if len(counts) == 2 else common)
            ]
    return tests


@dataclass
class Pattern:
    """Sample inputs with the same results and the same answers to every test."""

    results: tuple[bool | str | None, ...]
    answers: tuple[bool, ...]
    raises_today: bool
    count: int
    prices: list[Price]
    property_prices: dict[str, Price]


def _add(a: Price, b: Price) -> Price:
    return a[0] + b[0], a[1] + b[1]


class Search:
    """Cheapest tree for the recorded inputs, trying every allowed next step."""

    def __init__(
        self,
        formula: Formula,
        rows: Sequence[Row],
        tests: Sequence[Test],
        *,
        by_cost: bool,
        max_splits: int,
        min_samples: int,
    ):
        self.formula = formula
        self.tests = tests
        self.max_splits = max_splits
        self.min_samples = min_samples
        self.found: dict[tuple[Known, tuple[bool | None, ...]], tuple[Price, Tree]] = {}
        costs = [cost_of(predicate) for predicate in formula.checks]

        def price(seconds: float, cost: float) -> Price:
            return (cost, seconds) if by_cost else (seconds, cost)

        merged: dict[tuple[Any, ...], Pattern] = {}
        for row in rows:
            results = tuple("error" if isinstance(r, Exception) else r for r in row.results)
            answers = tuple(test(row.properties[test.name]) for test in tests)
            key = (results, answers)
            if key not in merged:
                merged[key] = Pattern(
                    results,
                    answers,
                    _walk(formula, Unseen(), row)[2],
                    0,
                    [(0.0, 0.0)] * len(costs),
                    dict.fromkeys(row.properties, (0.0, 0.0)),
                )
            pattern = merged[key]
            pattern.count += 1
            pattern.prices = [
                _add(old, price(s, c) if r is not None else (0.0, 0.0))
                for old, s, c, r in zip(
                    pattern.prices, row.seconds, costs, row.results, strict=True
                )
            ]
            for name, seconds in row.property_seconds.items():
                pattern.property_prices[name] = _add(
                    pattern.property_prices[name], price(seconds, 0.0)
                )
        self.patterns = list(merged.values())

    def run(self) -> Tree:
        return self._best(self.formula.nothing_known, (None,) * len(self.tests), self.patterns)[1]

    def _best(
        self, known: Known, answers: tuple[bool | None, ...], members: list[Pattern]
    ) -> tuple[Price, Tree]:
        settled = self.formula.root.value(known)
        if settled is not None:
            return (0.0, 0.0), settled
        if not members:
            return (0.0, 0.0), Unseen()
        key = (known, answers)
        if key in self.found:
            return self.found[key]
        if len(self.found) > MAX_STATES:
            raise ValueError(
                "too many checks or properties to plan; plan smaller groups separately"
            )

        best: tuple[Price, Tree] | None = None
        open_checks = self.formula.root.open_checks(known)
        for i in open_checks:
            if not self.formula.is_ready(i, known):
                continue
            if any(p.results[i] == "error" and not p.raises_today for p in members):
                continue
            total = _sum(p.prices[i] for p in members)
            if best is not None and total >= best[0]:
                continue
            branches: list[Tree] = []
            for result in (True, False):
                matching = [p for p in members if p.results[i] is result]
                price, tree = self._best(learn(known, i, result), answers, matching)
                total = _add(total, price)
                branches.append(tree)
            if best is None or total < best[0]:
                best = total, Ask(i, branches[0], branches[1])

        if len(open_checks) > 1 and sum(a is not None for a in answers) < self.max_splits:
            best = self._best_split(known, answers, members, best)
        assert best is not None, "the next check in the written order is always allowed"
        self.found[key] = best
        return best

    def _best_split(
        self,
        known: Known,
        answers: tuple[bool | None, ...],
        members: list[Pattern],
        best: tuple[Price, Tree] | None,
    ) -> tuple[Price, Tree] | None:
        measured = {t.name for t, a in zip(self.tests, answers, strict=True) if a is not None}
        for position, test in enumerate(self.tests):
            if answers[position] is not None:
                continue
            sides = {
                side: [p for p in members if p.answers[position] is side] for side in (True, False)
            }
            if min(sum(p.count for p in side) for side in sides.values()) < self.min_samples:
                continue
            total: Price = (0.0, 0.0)
            if test.name not in measured:
                total = _sum(p.property_prices[test.name] for p in members)
            trees = {}
            for side, matching in sides.items():
                answered = (*answers[:position], side, *answers[position + 1 :])
                price, trees[side] = self._best(known, answered, matching)
                total = _add(total, price)
            if best is None or total < best[0]:
                best = total, Split(test, trees[True], trees[False])
        return best


def _variable(test: Test) -> str:
    """A name that does not hide the function that measures the property."""
    return f"{test.name}_value" if test.name == name_of(test.measure) else test.name


def _sum(prices: Iterable[Price]) -> Price:
    total: Price = (0.0, 0.0)
    for price in prices:
        total = _add(total, price)
    return total


def _walk(formula: Formula, tree: Tree, row: Row) -> tuple[float, list[int], bool]:
    """Time, checks run and whether it raises, for a recorded input."""
    known, seconds, ran, measured = formula.nothing_known, 0.0, [], set()
    while not isinstance(tree, bool):
        if isinstance(tree, Split):
            name = tree.test.name
            if name not in measured:
                measured.add(name)
                seconds += row.property_seconds[name]
            tree = tree.yes if tree.test(row.properties[name]) else tree.no
            continue
        i = tree.check if isinstance(tree, Ask) else formula.root.open_checks(known)[0]
        ran.append(i)
        seconds += row.seconds[i]
        result = row.results[i]
        if not isinstance(result, bool):
            return seconds, ran, True
        known = learn(known, i, result)
        if isinstance(tree, Ask):
            tree = tree.passed if result else tree.failed
        elif (settled := formula.root.value(known)) is not None:
            tree = settled
    return seconds, ran, False


def _usage(formula: Formula, tree: Tree, rows: Sequence[Row]) -> Usage:
    total, runs = 0.0, [0] * len(formula.checks)
    for row in rows:
        seconds, ran, _ = _walk(formula, tree, row)
        total += seconds
        for i in ran:
            runs[i] += 1
    count = len(rows)
    cost = sum(n * cost_of(p) for n, p in zip(runs, formula.checks, strict=True))
    return Usage(total / count, cost / count, tuple(n / count for n in runs))


@dataclass(frozen=True)
class Plan(Data):
    """Which check to run next, given the results so far. Use it like the checks."""

    kind = "plan"

    group: Group
    formula: Formula
    tree: Tree
    minimise: Literal["time", "cost"]
    current: Usage
    """The written order, on sample inputs that were not used to make the plan."""
    expected: Usage
    """The plan, on the same inputs."""
    samples: int

    @property
    def __name__(self) -> str:
        return name_of(self.group)

    @property
    def saving(self) -> float:
        """Share of the current time or cost that the plan is expected to avoid."""
        if self.minimise == "cost":
            before, after = self.current.cost, self.expected.cost
        else:
            before, after = self.current.seconds, self.expected.seconds
        return 1 - after / before if before else 0.0

    def __call__(self, item: Any) -> Results:
        return Results(name_of(self.group), self.formula, self.tree, item)

    @property
    def source(self) -> str:
        """The plan as a Python generator, to review and paste into your code."""
        lines = [f"def {name_of(self.group)}(x):"]
        self._write(self.tree, self.formula.nothing_known, 1, frozenset(), lines)
        return "\n".join(lines)

    def _write(
        self, tree: Tree, known: Known, depth: int, measured: frozenset[str], lines: list[str]
    ) -> None:
        pad = "    " * depth
        if isinstance(tree, Unseen):
            note = "" if tree is self.tree else "  # not seen in the sample"
            for part in self.formula.root.parts:
                if part.value(known) is None:
                    lines.append(f"{pad}yield {describe_part(part.predicate)}(x){note}")
        elif isinstance(tree, Split):
            name = tree.test.name
            variable = _variable(tree.test)
            if name not in measured:
                function = getattr(tree.test.measure, "__name__", "")
                function = function if function.isidentifier() else f"get_{name}"
                lines.append(f"{pad}{variable} = {function}(x)")
            lines.append(f"{pad}if {tree.test.condition(variable)}:")
            self._write(tree.yes, known, depth + 1, measured | {name}, lines)
            lines.append(f"{pad}else:")
            self._write(tree.no, known, depth + 1, measured | {name}, lines)
        elif isinstance(tree, Ask):
            i, part = tree.check, self.formula.top_part[tree.check]
            call = f"{names(self.formula)[i]}(x)"
            if part.position == i:
                # all and any stop by themselves, so only the path that goes on matters.
                going_on = not self.group.decisive
                lines.append(f"{pad}yield {call}")
                rest = tree.passed if going_on else tree.failed
                self._write(rest, learn(known, i, going_on), depth, measured, lines)
                return
            for result, rest in ((True, tree.passed), (False, tree.failed)):
                after = learn(known, i, result)
                lines.append(f"{pad}if {call}:" if result else f"{pad}else:")
                if part.value(after) is not None:
                    lines.append(f"{pad}    yield {part.value(after)}")
                self._write(rest, after, depth + 1, measured, lines)

    def _content(self) -> dict[str, Any]:
        def usage(of: Usage) -> dict[str, Any]:
            return {"seconds": of.seconds, "cost": of.cost, "runs": list(of.runs)}

        return {
            "name": self.__name__,
            "decide": "any" if self.group.decisive else "all",
            "minimise": self.minimise,
            "samples": self.samples,
            "saving": self.saving,
            "checks": names(self.formula),
            "current": usage(self.current),
            "expected": usage(self.expected),
            "steps": self._steps(self.tree),
            "source": self.source,
        }

    def _steps(self, tree: Tree) -> dict[str, Any]:
        if isinstance(tree, Ask):
            return {
                "step": "check",
                "check": names(self.formula)[tree.check],
                "position": tree.check,
                "passed": self._steps(tree.passed),
                "failed": self._steps(tree.failed),
            }
        if isinstance(tree, Split):
            return {
                "step": "split",
                "property": tree.test.name,
                "operator": "<" if tree.test.is_threshold else "==",
                "value": plain(tree.test.against),
                "yes": self._steps(tree.yes),
                "no": self._steps(tree.no),
            }
        if isinstance(tree, Unseen):
            return {"step": "written_order"}
        return {"step": "answer", "answer": tree}

    def __str__(self) -> str:
        rows = [("mean per input", "current", "planned")]
        rows += [
            (f"runs of {name}", f"{before:.2f}", f"{after:.2f}")
            for name, before, after in zip(
                names(self.formula), self.current.runs, self.expected.runs, strict=True
            )
        ]
        rows.append(("time", duration(self.current.seconds), duration(self.expected.seconds)))
        if self.current.cost:
            rows.append(("cost", f"{self.current.cost:.4g}", f"{self.expected.cost:.4g}"))
        return "\n".join(
            [
                f"{name_of(self.group)}: {self.saving:.0%} less {self.minimise}, "
                f"checked on {self.samples:,} samples",
                "",
                *table(rows),
                "",
                self.source,
            ]
        )


def plan(
    decide: Decide,
    checks: Checks,
    samples: Iterable[Any],
    *,
    split_by: Mapping[str, Callable[[Any], Any]] | None = None,
    minimise: Literal["time", "cost"] = "time",
    max_splits: int = 2,
    min_samples: int = 30,
    min_gain: float = 0.05,
) -> Plan:
    """Measure the checks on sample inputs and find the best check to run at each point.

    `decide` is `all` or `any`, whichever you pass the results to.

    `split_by` names cheap properties of the input, such as `{"length": len}`. A
    property is only measured where the plan expects that to pay for itself.

    The plan is made from half of the samples. It is compared with simpler ones
    on the other half, and only kept if it saves at least `min_gain` more.
    Every check runs on every sample, so checks must be read-only.
    """
    group = checks.grouped(decide)
    formula = Formula(group)
    properties = dict(split_by or {})
    rng = random.Random(0)
    rows = [_record(formula, properties, item, rng) for item in samples]
    if len(rows) < 2:
        raise ValueError("a plan takes at least two samples")
    rng.shuffle(rows)  # inputs often follow a pattern, such as every other one failing
    learned, held_out = rows[::2], rows[1::2]

    def search(tests: Sequence[Test]) -> Tree:
        return Search(
            formula,
            learned,
            tests,
            by_cost=minimise == "cost",
            max_splits=max_splits,
            min_samples=min_samples,
        ).run()

    def total(usage: Usage) -> float:
        return usage.cost if minimise == "cost" else usage.seconds

    current = _usage(formula, Unseen(), held_out)
    chosen: Tree = Unseen()
    expected = current
    tests = _candidate_tests(learned, properties)
    for candidate in ([], tests) if tests else ([],):
        tree = search(candidate)
        usage = _usage(formula, tree, held_out)
        if total(usage) < total(expected) * (1 - min_gain):
            chosen, expected = tree, usage
    return Plan(group, formula, chosen, minimise, current, expected, len(held_out))
