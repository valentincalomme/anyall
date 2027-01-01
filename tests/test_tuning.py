"""Tests for checks that change their own order."""

import random
import time
from collections.abc import Iterable
from itertools import product
from typing import Any

import pytest

from anyall import check, checks, some, tune
from tests.clock import Clock


def fake(name: str, cost: float, after: Any = ()) -> Any:
    """A check that costs what it is told to, and looks up its result in the input."""

    def run(item: dict[str, Any]) -> bool:
        if item[name] == "error":
            raise ValueError(name)
        return bool(item[name])

    run.__name__ = name
    return check(cost=cost, after=after)(run)


def rows(count: int, seed: int = 0, **pass_rates: float) -> list[dict[str, bool]]:
    """Make items where each check passes at its own rate."""
    rng = random.Random(seed)
    return [{n: rng.random() < rate for n, rate in pass_rates.items()} for _ in range(count)]


def feed(tuned: Any, samples: Iterable[Any], decide: Any = all) -> None:
    """Ask for the answer about each item, and explore at the same moments each time."""
    tuned.random.seed(1)
    for item in samples:
        decide(tuned(item))


def answer(decide: Any, some_checks: Any, item: Any) -> Any:
    """What `all` or `any` makes of the checks, where an error is an answer too."""
    try:
        return decide(some_checks(item))
    except ValueError:
        return "error"


def in_use(tuned: Any) -> list[str]:
    """The names of the checks in the order that is in use."""
    return [part.__name__ for part in tuned.info().profile.best.parts]


class TestLearning:
    """The order follows what was measured."""

    def test_finds_the_cheaper_order_and_follows_a_change(self) -> None:
        """Costs can swap after a while, and the order has to follow."""
        slow, picky = fake("slow", 10), fake("picky", 1)
        tuned = tune(all, checks(slow, picky), explore=0.1, minimise="cost")
        feed(tuned, rows(3000, slow=0.95, picky=0.5))
        assert in_use(tuned) == ["picky", "slow"]

        slow.__check_cost__, picky.__check_cost__ = 1, 10
        feed(tuned, rows(9000, slow=0.5, picky=0.95))
        assert in_use(tuned) == ["slow", "picky"]
        assert tuned.info().changes == 2

    def test_can_minimise_time(self) -> None:
        """Without a cost, the clock decides."""

        def slow(x: int) -> bool:
            time.sleep(0.001)
            return True

        def quick(x: int) -> bool:
            return x % 2 == 0

        tuned = tune(all, checks(slow, quick), explore=0.5)
        feed(tuned, range(1500))
        assert in_use(tuned) == ["quick", "slow"]
        assert "in use: checks(quick, slow)" in str(tuned.info())

    def test_works_with_any(self) -> None:
        """Then the check that mostly passes goes first."""
        tuned = tune(any, checks(fake("a", 10), fake("b", 1)), explore=0.2, minimise="cost")
        feed(tuned, rows(3000, a=0.1, b=0.9), any)
        assert in_use(tuned) == ["b", "a"]

    def test_never_runs_a_check_before_the_one_it_relies_on(self) -> None:
        """`detail` is cheaper, but means nothing if `known` failed."""
        known = fake("known", 10)
        detail = fake("detail", 1, after=known)
        tuned = tune(all, checks(known, detail), explore=0.5, minimise="cost")
        feed(tuned, [{"known": n % 2 == 0, "detail": n % 4 == 0} for n in range(1000)])
        assert in_use(tuned) == ["known", "detail"]

    def test_drops_an_order_that_raises_new_errors(self) -> None:
        """Errors can start later, when other inputs come in."""
        present, positive = fake("present", 5), fake("positive", 1)
        tuned = tune(all, checks(present, positive), explore=0.3, minimise="cost")
        tuned.order = (1, 0)
        item = {"present": False, "positive": "error"}
        feed(tuned, [item, {"present": True, "positive": False}] * 1500)
        assert in_use(tuned) == ["present", "positive"]


class TestAnswers:
    """The answer is that of the order as written."""

    @pytest.mark.parametrize("rate", [0.0, 1.0], ids=["usual", "explored"])
    @pytest.mark.parametrize("decide", [all, any])
    def test_are_those_of_the_written_order(self, decide: Any, rate: float) -> None:
        """This holds for every combination of results, in four different orders."""
        a, b, c, d = (fake(name, 1) for name in "abcd")
        written = checks(a, some(b, c), d)
        tuned = tune(decide, written)
        for order in [(0, 1, 2), (2, 1, 0), (1, 2, 0), (2, 0, 1)]:
            for values in product([True, False, "error"], repeat=4):
                item = dict(zip("abcd", values, strict=True))
                tuned.order, tuned._rate = order, rate
                expected, actual = answer(decide, written, item), answer(decide, tuned, item)
                if expected == "error":
                    # Another order may settle it before it gets to the error.
                    assert actual in {"error", decide is any}
                else:
                    assert actual is expected, (order, item)

    def test_of_an_explored_input_can_be_explained(self) -> None:
        """Exploring already ran both checks, so nothing runs again."""
        calls: list[Any] = []

        def a(x: int) -> bool:
            calls.append("a")
            return False

        def b(x: int) -> bool:
            calls.append("b")
            return False

        tuned = tune(all, checks(a, b))
        tuned._rate = 1.0
        results = tuned(1)
        assert not all(results)
        assert not all(results)
        assert results.explain().failed == ["a", "b"]
        assert sorted(calls) == ["a", "b"]

    def test_stay_the_same_after_an_explanation(self) -> None:
        """An input can't be explored any more if some of its checks already ran."""
        tuned = tune(all, checks(fake("a", 1), fake("b", 1)))
        tuned._rate = 1.0
        results = tuned({"a": "error", "b": True})
        assert results.explain().failed == ["a"]
        with pytest.raises(ValueError, match="a"):
            all(results)
        assert tuned.info().explored == 0

    def test_ask_again_about_an_error(self) -> None:
        """Both b and c raise. Asking twice must not turn that into an answer."""
        tuned = tune(all, checks(*(fake(name, 1) for name in "abc")))
        tuned.order, tuned._rate = (1, 2, 0), 0.0
        results = tuned({"a": True, "b": "error", "c": "error"})
        for _ in range(3):
            with pytest.raises(ValueError, match=r"b|c"):
                all(results)

    def test_can_be_traced_to_the_order_in_use(self) -> None:
        """The text shows it as you would write it."""
        tuned = tune(all, checks(fake("a", 1), fake("b", 1)))
        tuned.order = (1, 0)
        assert repr(tuned) == "tune(checks(b, a))"


class TestExploring:
    """Now and then every check runs, to keep the statistics up to date."""

    def test_is_off_for_most_inputs(self) -> None:
        """They stop at the first failure, as the checks would without tuning."""
        calls: list[Any] = []
        tuned = tune(all, checks(lambda x: False, calls.append), explore=0)
        for x in range(100):
            assert not all(tuned(x))
        assert not calls
        assert tuned.info().explored == 0

    @pytest.mark.parametrize("explore", [0.01, 0.05])
    def test_stays_within_its_limit(self, explore: float) -> None:
        """The limit is about the cost that exploring adds, for checks that differ a lot."""
        calls = {"cheap": 0, "paid": 0}

        @check(cost=1)
        def cheap(x: int) -> bool:
            calls["cheap"] += 1
            return x % 10 == 0

        @check(cost=100)
        def paid(x: int) -> bool:
            calls["paid"] += 1
            return True

        tuned = tune(all, checks(cheap, paid), explore=explore, minimise="cost")
        inputs = 40_000
        feed(tuned, range(inputs))
        usual = inputs + 100 * inputs / 10
        extra = (calls["cheap"] + 100 * calls["paid"]) / usual - 1
        assert 0 < extra < explore * 1.5, "exploring cost more than allowed"
        assert tuned.info().extra == pytest.approx(explore, rel=0.05)


class TestStatistics:
    """What was learned does not count forever."""

    def test_expire(self, clock: Clock) -> None:
        """One second before the limit it still counts, and one second after it doesn't."""
        tuned = tune(all, checks(fake("a", 1), fake("b", 1)), ttl=60)
        tuned._rate = 1.0
        all(tuned({"a": True, "b": True}))
        clock.sleep(59)
        assert tuned.info().profile.recording.samples == 1
        clock.sleep(2)
        assert tuned.info().profile.recording.samples == 0

    def test_can_be_forgotten(self) -> None:
        """Useful after a change that makes everything from before wrong."""
        tuned = tune(all, checks(fake("a", 10), fake("b", 1)), explore=0.2, minimise="cost")
        feed(tuned, rows(2000, a=0.9, b=0.5))
        assert in_use(tuned) == ["b", "a"]
        tuned.reset()
        assert in_use(tuned) == ["a", "b"]
        assert tuned.info().inputs == 0


class TestMistakes:
    """Options that make no sense are refused."""

    @pytest.mark.parametrize(
        ("options", "message"),
        [
            pytest.param({"explore": 2}, "from 0 to 1", id="exploring more than always"),
            pytest.param({"window": 5}, "at least 50", id="too few inputs to learn from"),
            pytest.param({"minimise": "calls"}, '"time" or "cost"', id="an unknown goal"),
            pytest.param({"minimise": "cost"}, "no check has a cost", id="a cost nobody set"),
        ],
    )
    def test_are_explained(self, options: Any, message: str) -> None:
        """The message says which values are possible."""
        with pytest.raises(ValueError, match=message):
            tune(all, checks(lambda x: True), **options)
