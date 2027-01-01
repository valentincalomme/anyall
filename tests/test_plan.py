"""Tests for planning checks, with a split on properties of the input."""

import random
import time
from collections.abc import Callable, Iterable
from itertools import starmap
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from anyall import Checks, _plan, check, checks, every, plan, profile, some
from anyall._checks import Predicate, name_of

Item = dict[str, Any]


def fake(name: str, cost: float, after: tuple[Predicate, ...] = ()) -> Callable[[Item], bool]:
    """Make a check with a cost, which notes in the item that it ran."""

    def run(item: Item) -> bool:
        item["ran"].append(name)
        if item[name] is None:
            raise RuntimeError(name)
        return bool(item[name])

    run.__name__ = name
    return check(after=after, cost=cost)(run)


def run(function: Callable[[Item], Iterable[object]], item: Item) -> tuple[bool | str, list[str]]:
    """The answer about an item, or its error, with the checks that ran."""
    item = {**item, "ran": []}
    try:
        return all(function(item)), item["ran"]
    except RuntimeError as error:
        return f"error in {error}", item["ran"]


def nested() -> tuple[Checks, dict[str, float]]:
    """Make checks with a group and a dependency, and the cost of each."""
    costs = {"a": 5.0, "b": 1.0, "c": 3.0, "d": 2.0, "e": 4.0}
    a = fake("a", costs["a"])
    b, c = fake("b", costs["b"]), fake("c", costs["c"])
    d = fake("d", costs["d"], after=(a,))
    e = fake("e", costs["e"])
    return checks(a, some(b, c, d), e, name="nested"), costs


def make_items(seed: int, count: int, *, errors: bool = False) -> list[Item]:
    """Make items where small and large ones fail on other checks."""
    rng = random.Random(seed)
    items = []
    for _ in range(count):
        size = rng.randrange(100)
        item: Item = {k: rng.random() < (0.3 if size < 50 else 0.8) for k in "abcde"}
        item["b"] = rng.random() < 0.5
        item["e"] = rng.random() < (0.9 if size < 50 else 0.2)
        if errors and rng.random() < 0.1:
            item["c"] = None
        items.append({**item, "size": size, "ran": []})
    return items


def size(item: Item) -> int:
    """The property that the checks can be split on."""
    return int(item["size"])


def by_kind() -> tuple[Checks, list[Item]]:
    """Each kind of input fails a different check, so no single order suits both."""
    group = checks(fake("x", 1.0), fake("y", 1.0), name="by_kind")
    items = [
        {"x": n % 2 == 0, "y": n % 2 == 1, "kind": "xy"[n % 2 == 0], "ran": []}
        for n in map(random.Random(0).randrange, [10**6] * 400)
    ]
    return group, items


class TestAnswers:
    """A plan gives the same answer as the checks it was made from."""

    @settings(max_examples=20)
    @given(st.integers(0, 10_000))
    def test_stay_the_same_on_inputs_it_never_saw(self, seed: int) -> None:
        """Few samples don't show every combination, and the source has to be right as well."""
        group, _ = nested()
        made = plan(
            all, group, make_items(seed, 60), split={"size": size}, minimise="cost", smallest=5
        )
        scope: dict[str, Any] = {name_of(p): p for p in made.formula.checks}
        scope |= {"size": size, "some": some}
        exec(made.source, scope)
        for item in make_items(seed + 100, 300):  # includes combinations the plan never saw
            assert run(made, item)[0] == run(group, item)[0]
            assert run(scope["nested"], item)[0] == run(group, item)[0]

    def test_stay_the_same_for_any(self) -> None:
        """For any, a plan looks for a check that passes instead of one that fails."""
        a, b, c = starmap(fake, (("a", 20.0), ("b", 1.0), ("c", 3.0)))
        parts = checks(a, every(b, c), name="either")
        made = plan(any, parts, make_items(0, 200), split={"size": size}, minimise="cost")
        scope: dict[str, Any] = {name_of(p): p for p in made.formula.checks}
        exec(made.source, scope | {"size": size}, scope)
        assert made.saving > 0, "the plan is the written order, so this tests nothing"
        for item in make_items(9, 200):
            assert any(made(item)) == any(parts(item)) == any(scope["either"](item))

    def test_stay_the_same_if_used_for_the_other_builtin(self) -> None:
        """A plan for all stops early in another place, and that must not matter for any."""
        group = checks(fake("a", 5.0), fake("b", 1.0), some(fake("c", 1.0), fake("e", 1.0)))
        made = plan(all, group, make_items(0, 200), minimise="cost")
        for item in make_items(9, 200):
            assert any(made(item)) == any(group(item))

    def test_have_no_new_errors_on_the_samples(self) -> None:
        """A cheaper order is no option if it raises an error that was avoided before."""
        group, _ = nested()
        items = make_items(2, 2000, errors=True)
        made = plan(all, group, items, minimise="cost")
        for item in items:
            before = run(group, item)[0]
            if isinstance(before, bool):
                assert run(made, item)[0] is before

    def test_keep_a_check_that_can_raise_behind_its_guard(self) -> None:
        """`positive` is cheaper, but fails on what `present` stops."""
        present, positive = fake("present", 5.0), fake("positive", 1.0)
        items: list[Item] = [
            {"present": n % 3 != 0, "positive": n % 2 == 0 if n % 3 else None, "ran": []}
            for n in range(300)
        ]
        made = plan(all, checks(present, positive, name="guarded"), items, minimise="cost")
        assert made.source.index("present") < made.source.index("positive")


class TestCost:
    """A plan promises what it will cost."""

    def test_is_what_was_promised(self) -> None:
        """The promise is compared with what 4,000 other items really cost."""
        group, costs = nested()
        items, fresh = make_items(1, 2000), make_items(2, 4000)
        made = plan(all, group, items, split={"size": size}, minimise="cost")
        for function, usage in ((group, made.before), (made, made.after)):
            spent = [sum(costs[name] for name in run(function, item)[1]) for item in fresh]
            assert usage.cost == pytest.approx(sum(spent) / len(spent), rel=0.1)
        assert made.saving > 0.2, "the plan saves less than it could"

    def test_is_lowest_in_the_order_that_a_profile_finds(self) -> None:
        """A profile and a plan can both be right only if they agree."""

        def slow(x: int) -> bool:
            time.sleep(0.001)
            return x % 10 != 0

        def quick(x: int) -> bool:
            return x % 2 == 0

        group = checks(slow, quick, name="both")
        assert profile(all, group, range(100)).best.parts == (quick, slow)
        source = plan(all, group, range(100)).source
        assert source.index("quick") < source.index("slow")


class TestSplits:
    """A property of the input is used only if that pays off."""

    def test_on_a_property_that_pays_off(self) -> None:
        """With a check for each kind, one check is enough for every item."""
        group, items = by_kind()
        made = plan(all, group, items, split={"kind": lambda item: item["kind"]}, minimise="cost")
        assert made.after.cost == 1.0
        assert "if kind ==" in made.source

    def test_not_on_a_property_that_says_nothing(self) -> None:
        """Noise can look useful in a few samples, but not in the other half."""
        group, items = by_kind()
        noise = random.Random(1)
        made = plan(
            all, group, items, split={"noise": lambda item: noise.random()}, minimise="cost"
        )
        assert "noise" not in made.source

    @pytest.mark.parametrize(
        ("seconds", "pays_off"),
        [
            pytest.param(0.1, True, id="quick to measure"),
            pytest.param(2, False, id="slower than a check"),
        ],
    )
    def test_only_if_measuring_the_property_saves_time(
        self, seconds: float, pays_off: bool
    ) -> None:
        """Measuring it takes time too, for every input."""

        def kind(item: Item) -> str:
            time.sleep(seconds)
            return str(item["kind"])

        def x(item: Item) -> bool:
            time.sleep(1)
            return bool(item["x"])

        def y(item: Item) -> bool:
            time.sleep(1)
            return bool(item["y"])

        _, items = by_kind()
        made = plan(all, checks(x, y), items, split={"kind": kind})
        assert ("kind(x)" in made.source) is pays_off
        assert made.after.seconds == pytest.approx(1.1 if pays_off else made.before.seconds)


class TestReport:
    """A plan prints what it saves, and the code to copy."""

    def test_shows_runs_cost_and_code(self) -> None:
        """People decide with this report, so it needs the numbers and the code."""
        group, _ = nested()
        report = str(plan(all, group, make_items(1, 200), minimise="cost"))
        assert "less cost, checked on 100 samples" in report
        assert "runs of a" in report
        assert "def nested(x):" in report

    def test_leaves_out_a_cost_that_nobody_set(self) -> None:
        """A row with zeros would suggest that the checks are free."""
        report = str(plan(all, checks(lambda x: x > 1, lambda x: x > 2), range(10)))
        assert "\ntime" in report
        assert "\ncost" not in report


class TestMistakes:
    """What can't be planned is refused, with the reason."""

    def test_are_explained(self) -> None:
        """Each message says what to change."""
        inside = fake("inside", 1)
        outside = fake("outside", 1, after=(inside,))
        with pytest.raises(ValueError, match="inside another group"):
            plan(all, checks(some(inside, fake("other", 1)), outside), make_items(0, 4))
        with pytest.raises(ValueError, match="twice"):
            plan(all, checks(inside, some(inside)), make_items(0, 4))
        with pytest.raises(ValueError, match="two samples"):
            plan(all, checks(inside), [])

    def test_too_many_checks(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An answer that takes hours is worse than an error."""
        monkeypatch.setattr(_plan, "MAX_STATES", 2)
        group, _ = nested()
        with pytest.raises(ValueError, match="plan smaller groups"):
            plan(all, group, make_items(0, 60), minimise="cost")
