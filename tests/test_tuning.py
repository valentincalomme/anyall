import random
from itertools import product
from typing import Any

import pytest

from predicate_profiler import any_of, check, checks, self_tuning


def fake(name: str, cost: float, after: Any = ()) -> Any:
    """A check that costs what it is told to, and looks up its result in the input."""

    def run(item: dict[str, Any]) -> bool:
        if item[name] == "error":
            raise ValueError(name)
        return bool(item[name])

    run.__name__ = name
    return check(cost=cost, after=after)(run)


def rows(count: int, seed: int = 0, **pass_rates: float) -> list[dict[str, bool]]:
    rng = random.Random(seed)
    return [{n: rng.random() < rate for n, rate in pass_rates.items()} for _ in range(count)]


def feed(tuned: Any, samples: list[dict[str, bool]], decide: Any = all) -> None:
    tuned.random.seed(1)
    for item in samples:
        decide(tuned(item))


def answer(decide: Any, some_checks: Any, item: Any) -> Any:
    try:
        return decide(some_checks(item))
    except ValueError:
        return "error"


def in_use(tuned: Any) -> list[str]:
    return [part.__name__ for part in tuned.info().profile.best.parts]


def test_finds_the_cheaper_order_and_follows_a_change() -> None:
    slow, picky = fake("slow", 10), fake("picky", 1)
    tuned = self_tuning(all, checks(slow, picky), explore=0.1, minimise="cost")
    feed(tuned, rows(3000, slow=0.95, picky=0.5))
    assert in_use(tuned) == ["picky", "slow"]

    slow.__check_cost__, picky.__check_cost__ = 1, 10
    feed(tuned, rows(9000, slow=0.5, picky=0.95))
    assert in_use(tuned) == ["slow", "picky"]
    assert tuned.info().changes == 2


def test_can_minimise_time() -> None:
    def slow(x: int) -> bool:
        return sum(range(20_000)) > 0

    def quick(x: int) -> bool:
        return x % 2 == 0

    tuned = self_tuning(all, checks(slow, quick), explore=0.5)
    feed(tuned, range(1500))  # type: ignore[arg-type]
    assert in_use(tuned) == ["quick", "slow"]
    assert "in use: checks(quick, slow)" in str(tuned.info())


def test_works_with_any() -> None:
    tuned = self_tuning(any, checks(fake("a", 10), fake("b", 1)), explore=0.2, minimise="cost")
    feed(tuned, rows(3000, a=0.1, b=0.9), any)
    assert in_use(tuned) == ["b", "a"]


@pytest.mark.parametrize("rate", [0.0, 1.0], ids=["usual", "explored"])
@pytest.mark.parametrize("decide", [all, any])
def test_gives_the_answer_of_the_written_order(decide: Any, rate: float) -> None:
    a, b, c, d = (fake(name, 1) for name in "abcd")
    written = checks(a, any_of(b, c), d)
    tuned = self_tuning(decide, written)
    for order in [(0, 1, 2), (2, 1, 0), (1, 2, 0), (2, 0, 1)]:
        for values in product([True, False, "error"], repeat=4):
            item = dict(zip("abcd", values, strict=True))
            tuned.order, tuned._rate = order, rate
            expected, actual = answer(decide, written, item), answer(decide, tuned, item)
            if expected == "error":
                # Another order may settle it before it gets to the error.
                assert actual in ("error", decide is any)
            else:
                assert actual is expected, (order, item)


def test_an_explored_input_runs_each_check_once_and_can_be_explained() -> None:
    calls: list[Any] = []

    def a(x: int) -> bool:
        calls.append("a")
        return False

    def b(x: int) -> bool:
        calls.append("b")
        return False

    tuned = self_tuning(all, checks(a, b))
    tuned._rate = 1.0
    results = tuned(1)
    assert not all(results)
    assert not all(results)
    assert results.explain().failed == ["a", "b"]
    assert sorted(calls) == ["a", "b"]


def test_usual_inputs_stop_early() -> None:
    calls: list[Any] = []
    tuned = self_tuning(all, checks(lambda x: False, calls.append), explore=0)
    for x in range(100):
        assert not all(tuned(x))
    assert not calls
    assert tuned.info().explored == 0


def test_an_order_that_raises_new_errors_is_dropped() -> None:
    present, positive = fake("present", 5), fake("positive", 1)
    tuned = self_tuning(all, checks(present, positive), explore=0.3, minimise="cost")
    tuned.order = (1, 0)
    item = {"present": False, "positive": "error"}
    feed(tuned, [item, {"present": True, "positive": False}] * 1500)  # type: ignore[list-item]
    assert in_use(tuned) == ["present", "positive"]


def test_never_runs_a_check_before_the_one_it_relies_on() -> None:
    known = fake("known", 10)
    detail = fake("detail", 1, after=known)
    tuned = self_tuning(all, checks(known, detail), explore=0.5, minimise="cost")
    feed(tuned, [{"known": n % 2 == 0, "detail": n % 4 == 0} for n in range(1000)])
    assert in_use(tuned) == ["known", "detail"]


@pytest.mark.parametrize("explore", [0.01, 0.05])
def test_exploring_stays_within_its_limit(explore: float) -> None:
    calls = {"cheap": 0, "paid": 0}

    @check(cost=1)
    def cheap(x: int) -> bool:
        calls["cheap"] += 1
        return x % 10 == 0

    @check(cost=100)
    def paid(x: int) -> bool:
        calls["paid"] += 1
        return True

    tuned = self_tuning(all, checks(cheap, paid), explore=explore, minimise="cost")
    inputs = 40_000
    feed(tuned, range(inputs))  # type: ignore[arg-type]
    usual = inputs + 100 * inputs / 10
    extra = (calls["cheap"] + 100 * calls["paid"]) / usual - 1
    assert 0 < extra < explore * 1.5
    assert tuned.info().extra == pytest.approx(explore, rel=0.05)


def test_statistics_expire(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 0.0
    monkeypatch.setattr("predicate_profiler._tuning.monotonic", lambda: now)
    tuned = self_tuning(all, checks(fake("a", 1), fake("b", 1)), expire_after=60)
    tuned._rate = 1.0
    all(tuned({"a": True, "b": True}))
    now = 59
    assert tuned.info().profile.recording.samples == 1
    now = 61
    assert tuned.info().profile.recording.samples == 0


def test_reset_goes_back_to_the_written_order() -> None:
    tuned = self_tuning(all, checks(fake("a", 10), fake("b", 1)), explore=0.2, minimise="cost")
    feed(tuned, rows(2000, a=0.9, b=0.5))
    assert in_use(tuned) == ["b", "a"]
    tuned.reset()
    assert in_use(tuned) == ["a", "b"]
    assert tuned.info().inputs == 0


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
        self_tuning(all, checks(lambda x: True), **options)
