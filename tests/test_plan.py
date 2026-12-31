import random
import time
from collections.abc import Callable, Iterable
from itertools import starmap
from typing import Any

import pytest

from anyall import Checks, check, checks, every, plan, profile, some
from anyall._checks import Predicate, name_of

Item = dict[str, Any]


def fake(name: str, cost: float, after: tuple[Predicate, ...] = ()) -> Callable[[Item], bool]:
    def run(item: Item) -> bool:
        item["ran"].append(name)
        if item[name] is None:
            raise RuntimeError(name)
        return bool(item[name])

    run.__name__ = name
    return check(after=after, cost=cost)(run)


def run(function: Callable[[Item], Iterable[object]], item: Item) -> tuple[bool | str, list[str]]:
    item = {**item, "ran": []}
    try:
        return all(function(item)), item["ran"]
    except RuntimeError as error:
        return f"error in {error}", item["ran"]


def nested() -> tuple[Checks, dict[str, float]]:
    costs = {"a": 5.0, "b": 1.0, "c": 3.0, "d": 2.0, "e": 4.0}
    a = fake("a", costs["a"])
    b, c = fake("b", costs["b"]), fake("c", costs["c"])
    d = fake("d", costs["d"], after=(a,))
    e = fake("e", costs["e"])
    return checks(a, some(b, c, d), e, name="nested"), costs


def make_items(seed: int, count: int, *, errors: bool = False) -> list[Item]:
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
    return int(item["size"])


@pytest.mark.parametrize("seed", range(8))
def test_a_plan_always_gives_the_same_answer(seed: int) -> None:
    group, _ = nested()
    made = plan(all, group, make_items(seed, 60), split={"size": size}, minimise="cost", smallest=5)
    scope: dict[str, Any] = {name_of(p): p for p in made.formula.checks}
    scope |= {"size": size, "some": some}
    exec(made.source, scope)
    for item in make_items(seed + 100, 300):  # includes combinations the plan never saw
        assert run(made, item)[0] == run(group, item)[0]
        assert run(scope["nested"], item)[0] == run(group, item)[0]


def test_expected_cost_is_what_the_plan_costs() -> None:
    group, costs = nested()
    items, fresh = make_items(1, 2000), make_items(2, 4000)
    made = plan(all, group, items, split={"size": size}, minimise="cost")
    for function, usage in ((group, made.before), (made, made.after)):
        spent = [sum(costs[name] for name in run(function, item)[1]) for item in fresh]
        assert usage.cost == pytest.approx(sum(spent) / len(spent), rel=0.1)
    assert made.saving > 0.2


def test_no_new_errors_on_the_samples_it_learned_from() -> None:
    group, _ = nested()
    items = make_items(2, 2000, errors=True)
    made = plan(all, group, items, minimise="cost")
    for item in items:
        before = run(group, item)[0]
        if isinstance(before, bool):
            assert run(made, item)[0] is before


def by_kind() -> tuple[Checks, list[Item]]:
    """Each kind of input fails a different check, so no single order suits both."""
    group = checks(fake("x", 1.0), fake("y", 1.0), name="by_kind")
    items = [
        {"x": n % 2 == 0, "y": n % 2 == 1, "kind": "xy"[n % 2 == 0], "ran": []}
        for n in map(random.Random(0).randrange, [10**6] * 400)
    ]
    return group, items


def test_splits_on_a_property_that_pays_off() -> None:
    group, items = by_kind()
    made = plan(all, group, items, split={"kind": lambda item: item["kind"]}, minimise="cost")
    assert made.after.cost == 1.0
    assert "if kind ==" in made.source


def test_ignores_a_property_that_says_nothing() -> None:
    group, items = by_kind()
    noise = random.Random(1)
    made = plan(all, group, items, split={"noise": lambda item: noise.random()}, minimise="cost")
    assert "noise" not in made.source


@pytest.mark.parametrize(("seconds", "pays_off"), [(0.1, True), (2, False)])
def test_measures_a_property_only_if_that_saves_time(seconds: float, pays_off: bool) -> None:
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


def test_rejects_what_it_cannot_plan() -> None:
    inside = fake("inside", 1)
    outside = fake("outside", 1, after=(inside,))
    with pytest.raises(ValueError, match="inside another group"):
        plan(all, checks(some(inside, fake("other", 1)), outside), make_items(0, 4))
    with pytest.raises(ValueError, match="twice"):
        plan(all, checks(inside, some(inside)), make_items(0, 4))
    with pytest.raises(ValueError, match="two samples"):
        plan(all, checks(inside), [])


def test_report_shows_runs_cost_and_code() -> None:
    group, _ = nested()
    report = str(plan(all, group, make_items(1, 200), minimise="cost"))
    assert "less cost, checked on 100 samples" in report
    assert "runs of a" in report
    assert "def nested(x):" in report


def test_without_properties_it_finds_the_same_order_as_a_profile() -> None:
    def slow(x: int) -> bool:
        time.sleep(0.001)
        return x % 10 != 0

    def quick(x: int) -> bool:
        return x % 2 == 0

    group = checks(slow, quick, name="both")
    assert profile(all, group, range(100)).best.parts == (quick, slow)
    source = plan(all, group, range(100)).source
    assert source.index("quick") < source.index("slow")


def test_a_plan_for_any_gives_the_same_answer() -> None:
    a, b, c = starmap(fake, (("a", 20.0), ("b", 1.0), ("c", 3.0)))
    parts = checks(a, every(b, c), name="either")
    made = plan(any, parts, make_items(0, 200), split={"size": size}, minimise="cost")
    scope: dict[str, Any] = {name_of(p): p for p in made.formula.checks}
    exec(made.source, scope | {"size": size}, scope)
    assert made.saving > 0
    for item in make_items(9, 200):
        assert any(made(item)) == any(parts(item)) == any(scope["either"](item))


def test_a_plan_made_for_all_still_answers_any() -> None:
    group = checks(fake("a", 5.0), fake("b", 1.0), some(fake("c", 1.0), fake("e", 1.0)))
    made = plan(all, group, make_items(0, 200), minimise="cost")
    for item in make_items(9, 200):
        assert any(made(item)) == any(group(item))


def test_a_cheap_check_that_can_raise_stays_behind_its_guard() -> None:
    present, positive = fake("present", 5.0), fake("positive", 1.0)
    items: list[Item] = [
        {"present": n % 3 != 0, "positive": n % 2 == 0 if n % 3 else None, "ran": []}
        for n in range(300)
    ]
    made = plan(all, checks(present, positive, name="guarded"), items, minimise="cost")
    assert made.source.index("present") < made.source.index("positive")
