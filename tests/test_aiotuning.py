"""Tests for async checks that change how they run."""

import asyncio
import random
from collections.abc import Sequence
from itertools import count, product, starmap
from typing import Any

import pytest

from anyall import _aiotuning, aio, check
from anyall._aioplan import Row, Stages
from anyall._aiotuning import Trial
from tests.clock import Clock

Item = dict[str, Any]


class Service:
    """Something that checks wait for. Above its capacity, everything takes longer."""

    def __init__(self, capacity: float = float("inf")) -> None:
        """Start with nothing running."""
        self.capacity = capacity
        self.running = self.most = 0

    def check(self, name: str, seconds: float = 0.01, **details: Any) -> Any:
        """Make a check that waits for this service, and notes in the item that it ran."""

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
    """Make items where each check passes at its own rate."""
    rng = random.Random(0)
    return [{n: rng.random() < rate for n, rate in pass_rates.items()} for _ in range(count)]


async def feed(tuned: Any, items: Sequence[Item], clients: int = 1, decide: Any = aio.all) -> None:
    """Ask for the answer about each item, with a number of clients at the same time."""
    tuned.random.seed(1)
    queue = iter(items)

    async def client() -> None:
        for item in queue:
            await decide(tuned(item))

    await asyncio.gather(*(client() for _ in range(clients)))


def in_use(tuned: Any) -> list[list[str]]:
    """The names of the checks in the way that is in use, for each stage."""
    return [[c.__name__ for c in stage] for stage in tuned.info().best.stages]


class TestLearning:
    """The way to run the checks follows what was measured."""

    def test_learns_to_run_checks_together(self) -> None:
        """With three checks that nearly always pass, waiting for each is a waste."""
        service = Service()
        three = aio.checks(*(service.check(name) for name in "abc"))
        tuned = aio.tune(all, three, parallel=3, explore=0.2)
        asyncio.run(feed(tuned, rows(3000, a=0.9, b=0.9, c=0.9)))
        assert in_use(tuned) == [["a", "b", "c"]]
        info = tuned.info()
        assert info.after.measured == pytest.approx(0.01)
        assert info.before.predicted > 0.02, "one by one should be slower"
        assert "in use: aio.checks(aio.together(a, b, c))" in str(info)

    def test_only_changes_the_order_if_nothing_was_written_together(self) -> None:
        """More calls at once could be too much for a service, so that stays your choice."""
        service = Service()
        tuned = aio.tune(all, aio.checks(service.check("slow", 0.05), service.check("picky")))
        asyncio.run(feed(tuned, rows(8000, slow=0.9, picky=0.5)))
        assert in_use(tuned) == [["picky"], ["slow"]]
        assert service.most == 1

    def test_rejects_a_way_that_only_looks_faster(self) -> None:
        """A prediction can't know that the service gets slower with more calls, but a trial can."""
        service = Service(capacity=4)
        three = aio.checks(*(service.check(name) for name in "abc"))
        tuned = aio.tune(all, three, parallel=3, explore=0.2)
        asyncio.run(feed(tuned, rows(4000, a=0.5, b=0.5, c=0.5), clients=8))
        assert service.most > 8, "it never tried another way"
        assert in_use(tuned) == [["a"], ["b"], ["c"]]

    def test_waits_more_when_the_service_gets_busy(self) -> None:
        """A way that was good can become bad, without any change in the code."""
        service = Service()
        three = aio.checks(*(service.check(name) for name in "abc"))
        tuned = aio.tune(all, three, parallel=3, explore=0.2)
        asyncio.run(feed(tuned, rows(3000, a=0.5, b=0.5, c=0.5), clients=8))
        assert in_use(tuned) == [["a", "b", "c"]]
        service.capacity = 4
        asyncio.run(feed(tuned, rows(10_000, a=0.5, b=0.5, c=0.5), clients=8))
        assert len(in_use(tuned)) > 1, "it still runs everything together"
        # All together takes 60 ms now, and one by one 35 ms.
        assert tuned.info().after.seconds < 0.045, "it is about as slow as all together"

    def test_works_with_any(self) -> None:
        """Then the check that mostly passes goes first. Asking for all is a mistake."""
        service = Service()
        tuned = aio.tune(any, aio.checks(service.check("a"), service.check("b")), explore=0.2)
        asyncio.run(feed(tuned, rows(3000, a=0.1, b=0.9), decide=aio.any))
        assert in_use(tuned) == [["b"], ["a"]]
        with pytest.raises(ValueError, match=r"tuned for aio\.any"):
            asyncio.run(aio.all(tuned({"a": True, "b": True})))

    def test_shows_what_it_is_trying(self) -> None:
        """During a trial, half of the inputs go another way than the one in use."""
        service = Service()
        tuned = aio.tune(all, aio.checks(service.check("a"), service.check("b")))
        tuned.trial = Trial((((0,), (1,)), ((1,), (0,))))
        assert "trying: aio.checks(b, a)" in str(tuned.info())
        assert repr(tuned) == "aio.tune(aio.checks(a, b))"


class TestLimits:
    """You decide what it may spend."""

    def test_hold_for_the_number_of_calls(self) -> None:
        """Two calls per input is the limit here, and all together would be three."""
        service = Service()
        three = aio.checks(aio.together(*(service.check(name) for name in "abc")))
        tuned = aio.tune(all, three, calls=2, explore=0.2)
        asyncio.run(feed(tuned, rows(3000, a=0.5, b=0.5, c=0.5)))
        assert tuned.info().after.calls <= 2, "it makes more calls than allowed"

    def test_can_be_about_cost(self) -> None:
        """The free check is slower, and still goes first."""
        service = Service()
        paid, free = service.check("paid", cost=5), service.check("free", 0.05, cost=0.1)
        tuned = aio.tune(all, aio.checks(aio.together(paid, free)), minimise="cost", explore=0.2)
        asyncio.run(feed(tuned, rows(3000, paid=0.5, free=0.5)))
        assert in_use(tuned) == [["free"], ["paid"]]

    @pytest.mark.parametrize("explore", [0.02, 0.05])
    def test_hold_for_exploring(self, explore: float) -> None:
        """The limit is about the time that exploring adds, whatever the checks take."""
        service = Service()
        two = aio.checks(service.check("quick", 0.001), service.check("slow", 0.1))
        tuned = aio.tune(all, two, explore=explore)
        items = rows(20_000, quick=0.1, slow=1)
        asyncio.run(feed(tuned, items))
        usual = sum(0.001 + 0.1 * item["quick"] for item in items)
        spent = sum(0.001 * ("quick" in i["ran"]) + 0.1 * ("slow" in i["ran"]) for i in items)
        assert 0 < spent / usual - 1 < explore * 1.5, "exploring took more time than allowed"
        assert tuned.info().extra == pytest.approx(explore, rel=0.1)

    def test_keep_the_written_way_if_nothing_fits(self) -> None:
        """Half a call per input is impossible, and a wrong setting must not break anything."""
        service = Service()
        tuned = aio.tune(all, aio.checks(service.check("a")), calls=0.5, explore=0.2)
        asyncio.run(feed(tuned, rows(2000, a=0.5)))
        assert in_use(tuned) == [["a"]]
        assert tuned.info().changes == 0


class TestAnswers:
    """The answer is that of the checks as written."""

    @pytest.mark.parametrize("rate", [0.0, 1.0], ids=["usual", "explored"])
    @pytest.mark.parametrize("decide", [all, any])
    def test_are_those_of_the_written_way(self, decide: Any, rate: float) -> None:
        """This holds for every combination of results, in four different ways."""
        service = Service()
        a, b, c = starmap(service.check, zip("abc", (3, 1, 2), strict=True))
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
                        assert actual in {"error", decide is any}
                    else:
                        assert actual is expected, (way, item)
                    assert len(set(item["finished"])) == len(item["finished"])

        asyncio.run(main())

    def test_of_an_explored_input_can_be_explained(self) -> None:
        """Exploring runs the checks in a random order, and the explanation has the written one."""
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


class TestStatistics:
    """Only what is recent and complete counts."""

    def test_leave_out_a_cancelled_input(self, clock: Clock) -> None:
        """It stopped early, so its time would make this way look faster than it is."""
        tuned = aio.tune(all, aio.checks(Service().check("a", 100)), explore=0)

        async def main() -> None:
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(aio.all(tuned({"a": True})), 1)

        asyncio.run(main())
        assert tuned.info().after.measured is None

    def test_expire_and_can_be_reset(self, clock: Clock) -> None:
        """One second before the limit it still counts, and one second after it doesn't."""
        tuned = aio.tune(all, aio.checks(Service().check("a", 0)), ttl=60)
        tuned._rate = 1.0
        asyncio.run(aio.all(tuned({"a": True})))
        clock.sleep(59)
        assert tuned.info().samples == 1
        clock.sleep(2)
        assert tuned.info().samples == 0
        tuned.reset()
        assert tuned.info().inputs == 0

    def test_can_be_stored(self) -> None:
        """The data has the names of the checks, for each stage."""
        service = Service()
        tuned = aio.tune(all, aio.checks(service.check("a"), service.check("b")))
        found = tuned.info().dict()
        assert found["kind"] == "aio.tuning"
        assert found["after"]["stages"] == [["a"], ["b"]]
        assert found["trying"] is None

    def test_can_be_reset_during_a_search(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """What a search finds is about statistics that are gone by then."""
        service = Service()
        tuned = aio.tune(all, aio.checks(service.check("a"), service.check("b")), window=50)
        search = tuned.ways.search
        searches = 0

        def interrupted(found: Sequence[Row], parallel: int | None) -> list[Stages]:
            nonlocal searches
            searches += 1
            tuned.reset()
            return search(found, parallel)

        monkeypatch.setattr(tuned.ways, "search", interrupted)
        for item in rows(50, a=0.5, b=0.5):
            tuned._rate = 1.0
            asyncio.run(aio.all(tuned(item)))
        assert searches == 1
        assert tuned.info().inputs == 0, "statistics from before the reset are still there"
        assert tuned.info().changes == 0

    def test_can_all_expire_at_once(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """If inputs come in slower than statistics expire, there is nothing to learn from."""
        monkeypatch.setattr(_aiotuning, "monotonic", count().__next__)
        tuned = aio.tune(all, aio.checks(Service().check("a")), ttl=0.5)
        tuned._rate = 1.0
        asyncio.run(feed(tuned, rows(500, a=0.5)))
        assert tuned.info().samples == 0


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
            aio.tune(all, aio.checks(lambda x: True), **options)
