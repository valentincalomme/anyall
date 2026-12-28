import asyncio
import random
from collections.abc import Sequence
from itertools import product
from typing import Any

import pytest
from clock import Clock

from anyall import aio, check

Item = dict[str, Any]


class Service:
    """Something that checks wait for. Above its capacity, everything takes longer."""

    def __init__(self, capacity: float = float("inf")):
        self.capacity = capacity
        self.running = self.most = 0

    def check(self, name: str, seconds: float = 0.01, **details: Any) -> Any:
        async def run(item: Item) -> bool:
            item.setdefault("ran", []).append(name)
            self.running += 1
            self.most = max(self.most, self.running)
            try:
                await asyncio.sleep(seconds * max(1, self.running / self.capacity))
            finally:
                self.running -= 1
            item.setdefault("finished", []).append(name)
            if item[name] is None:
                raise RuntimeError(name)
            return bool(item[name])

        run.__name__ = name
        return check(**details)(run)


def rows(count: int, **pass_rates: float) -> list[Item]:
    rng = random.Random(0)
    return [{n: rng.random() < rate for n, rate in pass_rates.items()} for _ in range(count)]


async def feed(tuned: Any, items: Sequence[Item], clients: int = 1, decide: Any = aio.all) -> None:
    tuned.random.seed(1)
    queue = iter(items)

    async def client() -> None:
        for item in queue:
            await decide(tuned(item))

    await asyncio.gather(*(client() for _ in range(clients)))


def in_use(tuned: Any) -> list[list[str]]:
    return [[c.__name__ for c in stage] for stage in tuned.info().best.stages]


def test_learns_to_run_checks_together() -> None:
    service = Service()
    three = aio.checks(*(service.check(name) for name in "abc"))
    tuned = aio.tune(all, three, parallel=3, explore=0.2)
    asyncio.run(feed(tuned, rows(3000, a=0.9, b=0.9, c=0.9)))
    assert in_use(tuned) == [["a", "b", "c"]]
    info = tuned.info()
    assert info.after.measured == pytest.approx(0.01)
    assert info.before.predicted > 0.02
    assert "in use: aio.checks(aio.together(a, b, c))" in str(info)


def test_only_changes_the_order_if_nothing_was_written_together() -> None:
    service = Service()
    tuned = aio.tune(all, aio.checks(service.check("slow", 0.05), service.check("picky")))
    asyncio.run(feed(tuned, rows(8000, slow=0.9, picky=0.5)))
    assert in_use(tuned) == [["picky"], ["slow"]]
    assert service.most == 1


def test_rejects_a_way_that_only_looks_faster() -> None:
    service = Service(capacity=4)
    three = aio.checks(*(service.check(name) for name in "abc"))
    tuned = aio.tune(all, three, parallel=3, explore=0.2)
    asyncio.run(feed(tuned, rows(4000, a=0.5, b=0.5, c=0.5), clients=8))
    assert service.most > 8  # it did try
    assert in_use(tuned) == [["a"], ["b"], ["c"]]


def test_waits_more_when_the_service_gets_busy() -> None:
    service = Service()
    three = aio.checks(*(service.check(name) for name in "abc"))
    tuned = aio.tune(all, three, parallel=3, explore=0.2)
    asyncio.run(feed(tuned, rows(3000, a=0.5, b=0.5, c=0.5), clients=8))
    assert in_use(tuned) == [["a", "b", "c"]]
    service.capacity = 4
    asyncio.run(feed(tuned, rows(10_000, a=0.5, b=0.5, c=0.5), clients=8))
    assert len(in_use(tuned)) > 1
    # All together takes 60 ms now, and one by one 35 ms.
    assert tuned.info().after.seconds < 0.045


def test_stays_within_the_number_of_calls() -> None:
    service = Service()
    three = aio.checks(aio.together(*(service.check(name) for name in "abc")))
    tuned = aio.tune(all, three, calls=2, explore=0.2)
    asyncio.run(feed(tuned, rows(3000, a=0.5, b=0.5, c=0.5)))
    assert tuned.info().after.calls <= 2


def test_can_minimise_cost() -> None:
    service = Service()
    paid, free = service.check("paid", cost=5), service.check("free", 0.05, cost=0.1)
    tuned = aio.tune(all, aio.checks(aio.together(paid, free)), minimise="cost", explore=0.2)
    asyncio.run(feed(tuned, rows(3000, paid=0.5, free=0.5)))
    assert in_use(tuned) == [["free"], ["paid"]]


def test_works_with_any() -> None:
    service = Service()
    tuned = aio.tune(any, aio.checks(service.check("a"), service.check("b")), explore=0.2)
    asyncio.run(feed(tuned, rows(3000, a=0.1, b=0.9), decide=aio.any))
    assert in_use(tuned) == [["b"], ["a"]]
    with pytest.raises(ValueError, match=r"tuned for aio\.any"):
        asyncio.run(aio.all(tuned({"a": True, "b": True})))


@pytest.mark.parametrize("rate", [0.0, 1.0], ids=["usual", "explored"])
@pytest.mark.parametrize("decide", [all, any])
def test_gives_the_answer_of_the_written_way(decide: Any, rate: float) -> None:
    service = Service()
    a, b, c = (service.check(name, seconds) for name, seconds in zip("abc", (3, 1, 2), strict=True))
    written = aio.checks(a, b, c)
    tuned = aio.tune(decide, written, parallel=3)
    ask = aio.all if decide is all else aio.any

    async def answer(version: Any, item: Item) -> Any:
        try:
            return await ask(version(item))
        except RuntimeError:
            return "error"

    async def main() -> None:
        for way in [((0,), (1,), (2,)), ((2,), (0, 1)), ((0, 1, 2),), ((1, 2), (0,))]:
            for values in product([True, False, None], repeat=3):
                item: Item = dict(zip("abc", values, strict=True))
                tuned.way, tuned._rate = way, rate
                expected, actual = await answer(written, dict(item)), await answer(tuned, item)
                if expected == "error":
                    # Another way may settle it before it gets to the error.
                    assert actual in ("error", decide is any)
                else:
                    assert actual is expected, (way, item)
                assert len(set(item["finished"])) == len(item["finished"])

    asyncio.run(main())


def test_an_explored_input_can_be_explained() -> None:
    service = Service()
    a, b = service.check("a"), service.check("b")
    detail = service.check("detail", after=a)
    tuned = aio.tune(all, aio.checks(a, b, detail))
    tuned._rate = 1.0
    item: Item = {"a": False, "b": False, "detail": True}

    async def main() -> None:
        results = tuned(item)
        assert not await aio.all(results)
        explanation = await results.explain()
        assert explanation.failed == ["a", "b"]
        assert [part.name for part in explanation.parts] == ["a", "b", "detail"]
        assert explanation.parts[2].status == "skipped"

    asyncio.run(main())
    assert sorted(item["ran"]) == ["a", "b"]


@pytest.mark.parametrize("explore", [0.02, 0.05])
def test_exploring_stays_within_its_limit(explore: float) -> None:
    service = Service()
    two = aio.checks(service.check("quick", 0.001), service.check("slow", 0.1))
    tuned = aio.tune(all, two, explore=explore)
    items = rows(20_000, quick=0.1, slow=1)
    asyncio.run(feed(tuned, items))
    usual = sum(0.001 + 0.1 * item["quick"] for item in items)
    spent = sum(0.001 * ("quick" in i["ran"]) + 0.1 * ("slow" in i["ran"]) for i in items)
    assert 0 < spent / usual - 1 < explore * 1.5
    assert tuned.info().extra == pytest.approx(explore, rel=0.1)


def test_a_cancelled_input_is_not_counted(clock: Clock) -> None:
    tuned = aio.tune(all, aio.checks(Service().check("a", 100)), explore=0)

    async def main() -> None:
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(aio.all(tuned({"a": True})), 1)

    asyncio.run(main())
    assert tuned.info().after.measured is None


def test_statistics_expire_and_can_be_reset(clock: Clock) -> None:
    tuned = aio.tune(all, aio.checks(Service().check("a", 0)), ttl=60)
    tuned._rate = 1.0
    asyncio.run(aio.all(tuned({"a": True})))
    clock.sleep(59)
    assert tuned.info().samples == 1
    clock.sleep(2)
    assert tuned.info().samples == 0
    tuned.reset()
    assert tuned.info().inputs == 0


def test_info_is_data() -> None:
    service = Service()
    tuned = aio.tune(all, aio.checks(service.check("a"), service.check("b")))
    found = tuned.info().dict()
    assert found["kind"] == "aio.tuning"
    assert found["after"]["stages"] == [["a"], ["b"]]
    assert found["trying"] is None


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"explore": 2}, "from 0 to 1"),
        ({"window": 5}, "at least 50"),
        ({"minimise": "calls"}, "time"),
        ({"minimise": "cost"}, "no check has a cost"),
    ],
)
def test_rejects_wrong_options(options: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        aio.tune(all, aio.checks(lambda x: True), **options)
