import asyncio
import random
from collections.abc import Callable, Coroutine, Iterator
from itertools import combinations
from typing import Any

import pytest

from anyall import (
    aio,
    check,
    checks,
    some,
)
from anyall._aioplan import Row, Stages, _options, _raises, _replay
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


def test_one_by_one_stops_at_the_first_failure() -> None:
    both = aio.checks(fake("a"), fake("b"))
    item: Item = {"a": False, "b": True}
    assert asyncio.run(aio.all(both(item))) is False
    assert item["log"] == ["a starts"]
    assert asyncio.run(aio.any(both({"a": False, "b": True}))) is True


def test_together_cancels_what_is_still_running() -> None:
    both = aio.checks(aio.together(fake("slow", 1000), fake("quick", 1)))
    item: Item = {"slow": True, "quick": False}
    assert asyncio.run(asyncio.wait_for(aio.all(both(item)), 0.5)) is False
    assert item["log"] == ["slow starts", "quick starts", "slow cancelled"]


def test_cancelling_from_outside_leaves_nothing_running() -> None:
    both = aio.checks(aio.together(fake("a", 1000), fake("b", 1000)))
    item: Item = {"a": True, "b": True}

    async def main() -> int:
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(aio.all(both(item)), 0.01)
        return len(asyncio.all_tasks())

    assert asyncio.run(main()) == 1
    assert sorted(item["log"][2:]) == ["a cancelled", "b cancelled"]


def test_explain_runs_only_what_has_no_result() -> None:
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


def test_errors_are_raised_unless_the_answer_is_known() -> None:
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


def test_explaining_first_does_not_turn_an_error_into_an_answer() -> None:
    async def run() -> None:
        results = aio.checks(fake("broken"), fake("fails"))({"broken": None, "fails": False})
        await results.explain()
        with pytest.raises(RuntimeError, match="broken"):
            await aio.all(results)

    asyncio.run(run())


def test_refuses_mistakes_that_would_go_unnoticed() -> None:
    a = fake("a")
    b = fake("b", after=a)
    with pytest.raises(TypeError, match="a is async"):
        checks(a)
    with pytest.raises(TypeError, match="a is async"):
        some(a)
    with pytest.raises(ValueError, match="b must come after a"):
        aio.checks(aio.together(a, b))
    with pytest.raises(ValueError, match="twice"):
        aio.checks(a, a)
    with pytest.raises(TypeError, match=r"aio\.all"):
        bool(aio.checks(a)({"a": True}))
    with pytest.raises(ValueError, match="none can rely"):
        asyncio.run(aio.plan(any, aio.checks(a, b), []))


def every_way(left: frozenset[int]) -> Iterator[Stages]:
    if not left:
        yield ()
    for size in range(1, len(left) + 1):
        for stage in combinations(sorted(left), size):
            for rest in every_way(left - set(stage)):
                yield (stage, *rest)


@pytest.mark.parametrize("seed", range(12))
def test_options_match_trying_every_way(seed: int) -> None:
    rng = random.Random(seed)
    decisive = seed % 2 == 1
    needs: list[set[int]] = [set(), set(), set(), {0} if seed % 4 == 0 else set()]
    rows = []
    for _ in range(60):
        shared = rng.random()
        results: list[Any] = [(shared + rng.random()) / 2 > 0.4 for _ in range(4)]
        if seed % 3 == 0 and rng.random() < 0.1:
            results[2] = RuntimeError()
        if needs[3] and results[0] is not True:
            results[3] = None
        rows.append(Row(tuple(results), tuple(rng.expovariate(1 / (i + 1)) for i in range(4))))
    written: Stages = ((0,), (1,), (2,), (3,))
    prices = [1.0, 2.0, 1.0, 3.0]

    def allowed(stages: Stages) -> bool:
        seen: set[int] = set()
        for stage in stages:
            if any(not needs[i] <= seen for i in stage):
                return False
            seen |= set(stage)
        return all(
            _raises(written, row, decisive) or not _raises(stages, row, decisive) for row in rows
        )

    def value(stages: Stages) -> tuple[float, float]:
        seconds, runs = _replay(stages, rows, decisive)
        return seconds, sum(n * p for n, p in zip(runs, prices, strict=True))

    values = [value(stages) for stages in every_way(frozenset(range(4))) if allowed(stages)]
    found = _options(rows, needs, prices, written, decisive, 4)
    assert all(allowed(stages) for stages in found)
    fastest, _ = value(found[-1])
    _, cheapest = value(found[0])
    assert fastest <= min(seconds for seconds, _ in values) * 1.05
    assert cheapest == pytest.approx(min(price for _, price in values))


def orders(count: int) -> list[Item]:
    rng = random.Random(0)
    return [
        {"a": rng.random() < 0.9, "b": rng.random() < 0.9, "c": rng.random() < 0.3}
        for _ in range(count)
    ]


def test_limits_decide_between_waiting_and_calling() -> None:
    three = aio.checks(fake("a", 2), fake("b", 2), fake("c", 2))
    fastest = asyncio.run(aio.plan(all, three, orders(100)))
    assert len(fastest.best.stages) == 1
    frugal = asyncio.run(aio.plan(all, three, orders(100), calls=1.8))
    assert frugal.after.calls <= 1.8
    assert name_of(frugal.best.stages[0][0]) == "c"
    pairs = asyncio.run(aio.plan(all, three, orders(100), parallel=2))
    assert max(len(stage) for stage in pairs.best.stages) == 2
    with pytest.raises(ValueError, match="the least is"):
        asyncio.run(aio.plan(all, three, orders(100), calls=0.5))
    assert "suggested: aio.checks(aio.together(a, b, c))" in str(fastest)


def test_compare_measures_both() -> None:
    a, b = fake("a", 3), fake("b", 3)
    items = [{"a": True, "b": True} for _ in range(20)]
    current, other = aio.checks(a, b), aio.checks(aio.together(a, b))
    timed = asyncio.run(aio.compare(all, current, other, items, clients=5))
    assert timed.before == pytest.approx(0.006)
    assert timed.after == pytest.approx(0.003)


def test_a_plan_notices_when_running_together_is_slower() -> None:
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
    assert timed.options[-1].seconds > timed.options[-1].predicted * 1.1
