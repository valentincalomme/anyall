"""The same samples give the same advice, so that you can check it again."""

import asyncio
from collections.abc import Callable
from typing import TypeVar

from hypothesis import HealthCheck, given, settings

from anyall import aio, plan, profile
from tests.clock import Clock
from tests.properties.cases import Case, async_cases, cases

# All examples share one clock, and `twice` sets it back.
same_clock = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


T = TypeVar("T")


def twice(clock: Clock, measure: Callable[[], T]) -> tuple[T, T]:
    """Measure at the same time of day, because a later time is rounded in another way."""
    clock.now = 0
    first = measure()
    clock.now = 0
    return first, measure()


@same_clock
@given(case=cases())
def test_a_profile_is_the_same_each_time(clock: Clock, case: Case) -> None:
    """Measuring runs the checks in a random order, but the same one each time."""
    first, second = twice(clock, lambda: profile(case.decide, case.written, case.samples))
    assert first.json() == second.json()


@same_clock
@given(case=cases())
def test_a_plan_is_the_same_each_time(clock: Clock, case: Case) -> None:
    """Half of the samples are picked at random to learn from, and the same half each time."""
    split = {"size": lambda item: item["size"]}
    first, second = twice(
        clock, lambda: plan(case.decide, case.written, case.samples, split=split, smallest=1)
    )
    assert first.json() == second.json()
    assert first.source == second.source


@same_clock
@given(made=async_cases())
def test_an_async_plan_is_the_same_each_time(clock: Clock, made: tuple[Case, aio.Checks]) -> None:
    """This also holds for the ways that it tries out."""
    case, written = made
    first, second = twice(
        clock, lambda: asyncio.run(aio.plan(case.decide, written, case.samples, trials=2))
    )
    assert first.json() == second.json()
