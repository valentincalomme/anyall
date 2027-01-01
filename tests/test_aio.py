"""Tests for async checks: running them together, and planning that."""

import asyncio
import random
from collections.abc import Callable, Coroutine
from itertools import product
from typing import Any

import pytest

from anyall import (
    aio,
    check,
    checks,
    some,
)
from anyall._checks import name_of

Item = dict[str, Any]
AsyncCheck = Callable[[Item], Coroutine[Any, Any, bool]]


def fake(name: str, milliseconds: float = 0, **details: Any) -> AsyncCheck:
    """Passes if the item says so, and notes in the item what happened."""

    async def run(item: Item) -> bool:
        log = item.setdefault("log", [])
        log.append(f"{name} starts")
        try:
            await asyncio.sleep(milliseconds / 1000)
        except asyncio.CancelledError:
            log.append(f"{name} cancelled")
            raise
        if item[name] is None:
            raise RuntimeError(name)
        return bool(item[name])

    run.__name__ = name
    return check(**details)(run)


def orders(count: int) -> list[Item]:
    """Make items that mostly fail on c."""
    rng = random.Random(0)
    return [
        {"a": rng.random() < 0.9, "b": rng.random() < 0.9, "c": rng.random() < 0.3}
        for _ in range(count)
    ]


class TestRunning:
    """Checks run one by one, or together, until the answer is known."""

    def test_one_by_one_stops_at_the_first_failure(self) -> None:
        """The second check never starts, so its call is saved."""
        both = aio.checks(fake("a"), fake("b"))
        item: Item = {"a": False, "b": True}
        assert asyncio.run(aio.all(both(item))) is False
        assert item["log"] == ["a starts"]
        assert asyncio.run(aio.any(both({"a": False, "b": True}))) is True

    def test_together_cancels_what_is_still_running(self) -> None:
        """Nobody needs the result of the slow check any more once the quick one failed."""
        both = aio.checks(aio.together(fake("slow", 1000), fake("quick", 1)))
        item: Item = {"slow": True, "quick": False}
        assert asyncio.run(asyncio.wait_for(aio.all(both(item)), 0.5)) is False
        assert item["log"] == ["slow starts", "quick starts", "slow cancelled"]

    def test_cancelling_from_outside_leaves_nothing_running(self) -> None:
        """A web server cancels a request when the visitor leaves. Its calls have to stop too."""
        both = aio.checks(aio.together(fake("a", 1000), fake("b", 1000)))
        item: Item = {"a": True, "b": True}

        async def main() -> int:
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(aio.all(both(item)), 0.01)
            return len(asyncio.all_tasks())

        assert asyncio.run(main()) == 1
        assert sorted(item["log"][2:]) == ["a cancelled", "b cancelled"]


class TestExplanation:
    """An explanation adds only what is missing."""

    def test_runs_only_what_has_no_result(self) -> None:
        """Checks that already finished keep their result, and errors are shown."""
        three = aio.checks(fake("a"), aio.together(fake("b", 5), fake("c")), lambda item: item["d"])
        item: Item = {"a": True, "b": None, "c": False, "d": True}

        async def main() -> str:
            results = three(item)
            assert not await aio.all(results)
            explanation = await results.explain()
            assert explanation.failed == ["b", "c"]
            return str(explanation)

        assert "error    b: RuntimeError('b')" in asyncio.run(main())
        assert item["log"].count("a starts") == item["log"].count("c starts") == 1

    def test_stops_when_it_is_cancelled(self) -> None:
        """A cancelled check has no result, so an explanation would be incomplete."""

        async def cancelled(item: Item) -> bool:
            raise asyncio.CancelledError

        with pytest.raises(asyncio.CancelledError):
            asyncio.run(aio.checks(cancelled)({}).explain())


class TestErrors:
    """An error matters only if the answer depends on it."""

    def test_are_raised_unless_the_answer_is_known(self) -> None:
        """Before and after an explanation, the same error comes out."""
        both = aio.checks(aio.together(fake("broken", 5), fake("quick")))
        assert asyncio.run(aio.all(both({"broken": None, "quick": False}))) is False
        with pytest.raises(RuntimeError):
            asyncio.run(aio.all(both({"broken": None, "quick": True})))

        async def after_explaining() -> None:
            results = both({"broken": None, "quick": True})
            await results.explain()
            await aio.all(results)

        with pytest.raises(RuntimeError):
            asyncio.run(after_explaining())

    def test_do_not_become_an_answer_by_explaining_first(self) -> None:
        """Without the explanation, the second check would never have run."""

        async def run() -> None:
            results = aio.checks(fake("broken"), fake("fails"))({"broken": None, "fails": False})
            await results.explain()
            with pytest.raises(RuntimeError, match="broken"):
                await aio.all(results)

        asyncio.run(run())


class TestPlan:
    """A plan finds the fastest way within your limits."""

    def test_limits_decide_between_waiting_and_calling(self) -> None:
        """More calls at once save time, and a limit says how many that may be."""
        three = aio.checks(fake("a", 2), fake("b", 2), fake("c", 2))
        fastest = asyncio.run(aio.plan(all, three, orders(100)))
        assert len(fastest.best.stages) == 1
        frugal = asyncio.run(aio.plan(all, three, orders(100), calls=1.8))
        assert frugal.after.calls <= 1.8, "it makes more calls than allowed"
        assert name_of(frugal.best.stages[0][0]) == "c"
        pairs = asyncio.run(aio.plan(all, three, orders(100), parallel=2))
        assert max(len(stage) for stage in pairs.best.stages) == 2
        with pytest.raises(ValueError, match="the least is"):
            asyncio.run(aio.plan(all, three, orders(100), calls=0.5))
        assert "suggested: aio.checks(aio.together(a, b, c))" in str(fastest)

    def test_notices_when_running_together_is_slower(self) -> None:
        """Like a database that handles one query at a time."""
        lock = asyncio.Lock()

        def queued(name: str) -> AsyncCheck:
            async def run(item: Item) -> bool:
                async with lock:
                    await asyncio.sleep(0.002)
                return bool(item[name])

            run.__name__ = name
            return run

        three = aio.checks(queued("c"), queued("a"), queued("b"))
        trusting = asyncio.run(aio.plan(all, three, orders(100), trials=0))
        assert len(trusting.best.stages) == 1
        timed = asyncio.run(aio.plan(all, three, orders(100)))
        assert timed.best is three
        # Queries wait for each other, so it takes about 1.3 times what was predicted.
        assert timed.options[-1].seconds > timed.options[-1].predicted * 1.1, (
            "the trial did not notice the queue"
        )

    @pytest.mark.parametrize(
        ("trials", "tried"),
        [
            pytest.param(1, [False, False, False, True], id="only the fastest"),
            pytest.param(2, [True, False, False, True], id="also the one with the fewest calls"),
        ],
    )
    def test_tries_the_extremes_first(self, trials: int, tried: list[bool]) -> None:
        """If not every way may be tried, these have the most to gain."""
        three = aio.checks(fake("a", 2), fake("b", 2), fake("c", 2))
        items = [{"a": a, "b": b, "c": c} for a, b, c in product([True, False], repeat=3)]
        made = asyncio.run(aio.plan(all, three, items * 50, trials=trials))
        assert [option.measured is not None for option in made.options] == tried


class TestCompare:
    """Two versions are timed as they run in production."""

    def test_measures_both(self) -> None:
        """One by one takes twice as long as together."""
        a, b = fake("a", 3), fake("b", 3)
        items = [{"a": True, "b": True} for _ in range(20)]
        current, other = aio.checks(a, b), aio.checks(aio.together(a, b))
        timed = asyncio.run(aio.compare(all, current, other, items, clients=5))
        assert timed.before == pytest.approx(0.006)
        assert timed.after == pytest.approx(0.003)

    def test_needs_an_input_for_each(self) -> None:
        """Each input goes to one of the two, so one input leaves the other without any."""
        with pytest.raises(ValueError, match="at least two"):
            asyncio.run(aio.compare(all, aio.checks(), aio.checks(), [1]))


class TestMistakes:
    """These would otherwise go unnoticed, or give a wrong answer."""

    @pytest.mark.parametrize("make", [checks, some])
    def test_an_async_check_among_others(self, make: Callable[..., object]) -> None:
        """Without await, it would count as a pass."""
        with pytest.raises(TypeError, match="a is async"):
            make(fake("a"))

    def test_the_same_check_twice(self) -> None:
        """It would be the same check with two results."""
        a = fake("a")
        with pytest.raises(ValueError, match="twice"):
            aio.checks(a, a)

    def test_together_with_what_it_relies_on(self) -> None:
        """Together, b would start before a has passed."""
        a = fake("a")
        with pytest.raises(ValueError, match="b must come after a"):
            aio.checks(aio.together(a, fake("b", after=a)))

    def test_results_without_all_or_any(self) -> None:
        """Results are always true by themselves, so `if` would let everything through."""
        with pytest.raises(TypeError, match=r"aio\.all"):
            bool(aio.checks(fake("a"))({"a": True}))

    def test_any_with_a_check_that_relies_on_another(self) -> None:
        """Once a passes, any is done, so b would never run."""
        a = fake("a")
        with pytest.raises(ValueError, match="none can rely"):
            asyncio.run(aio.plan(any, aio.checks(a, fake("b", after=a)), []))

    def test_a_plan_with_too_little_to_learn_from(self) -> None:
        """Half of the samples are for learning, and the other half for checking."""
        with pytest.raises(ValueError, match="at least two samples"):
            asyncio.run(aio.plan(all, aio.checks(fake("a")), [{"a": True}]))

    def test_a_plan_for_more_checks_than_it_can_handle(self) -> None:
        """The number of ways to run checks together grows too fast to try them all."""
        many = aio.checks(*(fake(name) for name in "abcdefgh"))
        with pytest.raises(ValueError, match="up to 7 checks"):
            asyncio.run(aio.plan(all, many, []))
