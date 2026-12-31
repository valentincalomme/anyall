"""Whatever order checks run in, the answer stays the same.

Hypothesis makes up the checks: how they are grouped, which rely on others, how long they
take, and what they return. Checks only read their input, because reordering is not safe
for checks that change it.
"""

import asyncio
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from itertools import product
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from anyall import Checks, aio, check, checks, every, plan, profile, some, tune
from anyall._checks import Group, Predicate, name_of

Item = dict[str, Any]
Answer = bool | str
SECONDS = st.sampled_from([0.0, 0.001, 0.01, 0.1])
RESULTS = (True, False, "error")

same_answer = settings(deadline=None)  # a slow machine must not fail these tests


@dataclass(frozen=True)
class Case:
    """Checks, and every input that can tell them apart."""

    decide: Callable[..., bool]
    parts: tuple[Predicate, ...]
    items: list[Item]
    samples: list[Item]
    too_early: list[str]
    """Checks that ran although a check they rely on had not passed."""

    @property
    def written(self) -> Checks:
        return checks(*self.parts, name="written")


def make_check(
    name: str, seconds: float, needs: Sequence[str], after: Sequence[Predicate], log: list[str]
) -> Predicate:
    def run(item: Item) -> bool:
        if any(item[need] is not True for need in needs):
            log.append(name)
        time.sleep(seconds)
        if item[name] == "error":
            raise ValueError(name)
        return bool(item[name])

    run.__name__ = name
    return check(after=after)(run)


@st.composite
def cases(draw: st.DrawFn) -> Case:
    decide = draw(st.sampled_from([all, any]))
    names = "abcde"[: draw(st.integers(2, 5))]
    log: list[str] = []
    parts: list[Predicate] = []
    single: list[Predicate] = []  # what later checks may rely on
    left = list(names)
    while left:
        size = draw(st.integers(1, min(3, len(left))))
        made = []
        for name in left[:size]:
            # With any, a check never runs after another one passed.
            after = draw(st.lists(st.sampled_from(single), max_size=1)) if single else []
            needs = [name_of(p) for p in after]
            made.append(make_check(name, draw(SECONDS), needs, after, log))
        left = left[size:]
        if size == 1:
            parts += made
            single += made if decide is all else []
        else:
            parts.append(draw(st.sampled_from([some, every]))(*made))
    items: list[Item] = [
        {**dict(zip(names, results, strict=True)), "size": len(names) * n % 7}
        for n, results in enumerate(product(RESULTS, repeat=len(names)))
    ]
    samples = draw(st.lists(st.sampled_from(items), min_size=2, max_size=30))
    return Case(decide, tuple(parts), items, samples, log)


def logic(part: Predicate, item: Item) -> bool | None:
    """The result of a check, or None if errors leave it open."""
    if not isinstance(part, Group):
        return None if item[name_of(part)] == "error" else item[name_of(part)]
    return combine([logic(p, item) for p in part.checks], part.decisive)


def combine(values: list[bool | None], decisive: bool) -> bool | None:
    if decisive in values:
        return decisive
    return None if None in values else not decisive


def answer(decide: Callable[..., bool], function: Any, item: Item) -> Answer:
    try:
        return decide(function(item))
    except ValueError:
        return "error"


def in_plain_python(case: Case, item: Item) -> Answer:
    """What a reader expects of the written order, without this package's iterator."""

    def results(item: Item) -> Iterator[bool]:
        for part in case.parts:
            yield part(item)

    return answer(case.decide, results, item)


def assert_right(case: Case, found: Answer, item: Item) -> None:
    right = combine([logic(part, item) for part in case.parts], case.decide is any)
    assert found is right or (found == "error" and "error" in item.values()), item


def assert_never_wrong(case: Case, function: Any) -> None:
    """An order may run into an error that another avoids, but never gives another answer."""
    for item in case.items:
        assert_right(case, answer(case.decide, function, item), item)
    assert case.too_early == []


@same_answer
@given(cases())
def test_checks_do_what_plain_python_does(case: Case) -> None:
    for item in case.items:
        assert answer(case.decide, case.written, item) == in_plain_python(case, item), item
    assert case.too_early == []


@same_answer
@given(cases())
def test_explaining_does_not_change_the_answer(case: Case) -> None:
    for item in case.items:
        results = case.written(item)
        before = answer(case.decide, lambda _, results=results: results, item)
        results.explain()
        after = answer(case.decide, lambda _, results=results: results, item)
        assert after == before, item
        assert_right(case, after, item)
    assert case.too_early == []


@same_answer
@given(cases())
def test_the_best_order_of_a_profile(case: Case) -> None:
    best = profile(case.decide, case.written, case.samples).best
    assert_never_wrong(case, best)
    for item in case.samples:
        if (before := in_plain_python(case, item)) != "error":
            assert answer(case.decide, best, item) is before, item


@same_answer
@given(cases())
def test_a_plan_and_its_source(case: Case) -> None:
    made = plan(
        case.decide,
        case.written,
        case.samples,
        split={"size": lambda item: item["size"]},
        smallest=1,
        gain=0,
    )
    assert_never_wrong(case, made)
    scope: dict[str, Any] = {name_of(p): p for p in made.formula.checks}
    scope |= {"some": some, "every": every, "get_size": lambda item: item["size"]}
    exec(made.source, scope)
    assert_never_wrong(case, scope["written"])


@pytest.mark.parametrize("rate", [0.0, 1.0], ids=["usual", "explored"])
@same_answer
@given(case=cases(), data=st.data())
def test_self_tuning_in_any_order(rate: float, case: Case, data: st.DataObject) -> None:
    tuned = tune(case.decide, case.written)
    order = data.draw(st.permutations(range(len(case.parts))))
    for item in case.items:
        tuned.order, tuned._rate = tuple(order), rate
        if (before := in_plain_python(case, item)) != "error":
            assert answer(case.decide, tuned, item) is before, item
        results = tuned(item)
        before = answer(case.decide, lambda _, results=results: results, item)
        results.explain()
        assert answer(case.decide, lambda _, results=results: results, item) == before, item
    assert_never_wrong(case, tuned)


@same_answer
@given(cases())
def test_self_tuning_while_it_learns(case: Case) -> None:
    tuned = tune(case.decide, case.written, window=50, gain=0)
    for item in (case.samples * 100)[:100] + case.items:
        tuned._rate = 1.0
        if (before := in_plain_python(case, item)) != "error":
            assert answer(case.decide, tuned, item) is before, item
    assert case.too_early == []


@st.composite
def async_cases(draw: st.DrawFn) -> tuple[Case, aio.Checks]:
    decide = draw(st.sampled_from([all, any]))
    names = "abcd"[: draw(st.integers(2, 4))]
    log: list[str] = []
    stages: list[list[Predicate]] = []
    earlier: list[Predicate] = []
    left = list(names)
    while left:
        size = draw(st.integers(1, len(left)))
        stage = []
        for name in left[:size]:
            can_rely = decide is all and earlier
            after = draw(st.lists(st.sampled_from(earlier), max_size=1)) if can_rely else []
            stage.append(make_async_check(name, draw(SECONDS), after, log))
        left = left[size:]
        earlier += stage
        stages.append(stage)
    items: list[Item] = [
        dict(zip(names, results, strict=True)) for results in product(RESULTS, repeat=len(names))
    ]
    samples = draw(st.lists(st.sampled_from(items), min_size=2, max_size=10))
    case = Case(decide, tuple(earlier), items, samples, log)
    return case, aio.checks(*(aio.together(*stage) for stage in stages))


def make_async_check(
    name: str, seconds: float, after: Sequence[Predicate], log: list[str]
) -> Predicate:
    needs = [name_of(p) for p in after]

    async def run(item: Item) -> bool:
        if any(item[need] is not True for need in needs):
            log.append(name)
        await asyncio.sleep(seconds)
        if item[name] == "error":
            raise ValueError(name)
        return bool(item[name])

    run.__name__ = name
    return check(after=after)(run)


@same_answer
@given(async_cases())
def test_async_checks_together_and_planned(made: tuple[Case, aio.Checks]) -> None:
    case, written = made
    decide = aio.all if case.decide is all else aio.any

    async def found(results: aio.Results) -> Answer:
        try:
            return await decide(results)
        except ValueError:
            return "error"

    async def main() -> None:
        planned = await aio.plan(case.decide, written, case.samples, trials=2)
        for way in (written, *(option.checks for option in planned.options)):
            for item in case.items:
                results = way(item)
                before = await found(results)
                assert_right(case, before, item)
                await results.explain()
                after = await found(results)
                assert_right(case, after, item)
                if all(len(stage) == 1 for stage in way.stages):
                    assert after == before, item
                # If checks run together, whichever finishes first decides: an error or an answer.
                assert before in ("error", after), item

    asyncio.run(main())
    assert case.too_early == []


@same_answer
@given(made=async_cases(), data=st.data(), rate=st.sampled_from([0.0, 1.0]))
def test_async_self_tuning_in_any_way(
    made: tuple[Case, aio.Checks], data: st.DataObject, rate: float
) -> None:
    case, written = made
    decide = aio.all if case.decide is all else aio.any
    tuned = aio.tune(case.decide, written)
    way: list[tuple[int, ...]] = []
    left = set(range(len(written.checks)))
    while left:
        ready = [
            i
            for i in left
            if not written.needs(written.checks[i]) & {written.checks[j] for j in left}
        ]
        stage = data.draw(st.lists(st.sampled_from(ready), min_size=1, unique=True))
        way.append(tuple(stage))
        left -= set(stage)

    async def found(results: aio.Results) -> Answer:
        try:
            return await decide(results)
        except ValueError:
            return "error"

    async def main() -> None:
        for item in case.items:
            tuned.way, tuned._rate = tuple(way), rate
            results = tuned(item)
            before, expected = await found(results), await found(written(item))
            assert_right(case, before, item)
            if expected != "error":
                assert before is expected, item
            await results.explain()
            after = await found(results)
            assert_right(case, after, item)
            if all(len(stage) == 1 for stage in way):
                assert after == before, item
            # If checks run together, whichever finishes first decides: an error or an answer.
            assert before in ("error", after), item

    asyncio.run(main())
    assert case.too_early == []
