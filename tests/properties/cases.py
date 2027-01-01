"""Checks that Hypothesis makes up, with every input that can tell them apart.

It decides how they are grouped, which rely on others, how long they take, and what they
return. Checks only read their input, because reordering is not safe for checks that change it.
"""

import asyncio
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from itertools import product, starmap
from typing import Any

from hypothesis import strategies as st

from anyall import Checks, aio, check, checks, every, some
from anyall._checks import Group, Predicate, name_of

Item = dict[str, Any]
Answer = bool | str
SECONDS = st.sampled_from([0.0, 0.001, 0.01, 0.1])
RESULTS = (True, False, "error")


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
        """The checks in the order that someone wrote them."""
        return checks(*self.parts, name="written")


def make_check(
    name: str, seconds: float, needs: Sequence[str], after: Sequence[Predicate], log: list[str]
) -> Predicate:
    """Make a check that looks up its result, and notes in the log if it ran too early."""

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
    """Make up checks, some of them in groups, for `all` or `any`."""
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
    """The result of a group from those of its checks, or None if errors leave it open."""
    if decisive in values:
        return decisive
    return None if None in values else not decisive


def answer(decide: Callable[..., bool], function: Any, item: Item) -> Answer:
    """What `all` or `any` makes of the checks, where an error is an answer too."""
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
    """Fail if this is another answer than the results lead to. An error is not wrong."""
    right = combine([logic(part, item) for part in case.parts], case.decide is any)
    assert found is right or (found == "error" and "error" in item.values()), item


def assert_never_wrong(case: Case, function: Any) -> None:
    """An order may run into an error that another avoids, but never gives another answer."""
    for item in case.items:
        assert_right(case, answer(case.decide, function, item), item)
    assert case.too_early == []


@st.composite
def async_cases(draw: st.DrawFn) -> tuple[Case, aio.Checks]:
    """Make up async checks that run one by one or together."""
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
    return case, aio.checks(*starmap(aio.together, stages))


def make_async_check(
    name: str, seconds: float, after: Sequence[Predicate], log: list[str]
) -> Predicate:
    """Make a check like `make_check` does, that waits instead of working."""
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


async def async_answer(decide: Callable[..., bool], results: aio.Results) -> Answer:
    """The answer of `aio.all` or `aio.any`, whichever goes with this builtin."""
    try:
        return await (aio.all if decide is all else aio.any)(results)
    except ValueError:
        return "error"
