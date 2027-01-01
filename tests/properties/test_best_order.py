"""What is suggested is as good as the best of everything that could be tried."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import combinations, permutations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from anyall._aioplan import Row, Stages, _options, _raises, _replay
from anyall._checks import every
from anyall._profile import DECIDED, RAISED, SKIPPED, UNDECIDED, Recording
from tests.helpers import make_checks

SIZE = 4
COSTS = st.floats(0.001, 100)


@dataclass(frozen=True)
class Recorded:
    """What some checks did on a number of inputs."""

    needs: dict[int, list[int]]
    rows: list[tuple[list[int], list[float]]]


@st.composite
def recordings(draw: st.DrawFn) -> Recorded:
    """Make up what four checks did, with errors, and with checks that rely on others."""
    needs = draw(st.sampled_from([{}, {2: [0]}, {2: [0], 3: [1]}, {3: [0, 1]}]))
    rows = []
    outcomes = st.sampled_from([UNDECIDED, UNDECIDED, DECIDED, DECIDED, RAISED])
    for _ in range(draw(st.integers(1, 12))):
        results = [draw(outcomes) for _ in range(SIZE)]
        for i, required in needs.items():
            if any(results[j] != UNDECIDED for j in required):
                results[i] = SKIPPED
        rows.append((results, [0.0 if r == SKIPPED else draw(COSTS) for r in results]))
    return Recorded(needs, rows)


def seconds_in(order: Sequence[int], recorded: Recorded) -> float:
    """Straightforward simulation, to compare the merged version against."""
    total = 0.0
    for results, seconds in recorded.rows:
        for i in order:
            total += seconds[i]
            if results[i] != UNDECIDED:
                break
    return total


def is_safe(order: Sequence[int], recorded: Recorded) -> bool:
    """Whether every check comes after what it relies on, and no input gets a new error."""

    def outcome(results: list[int], order: Sequence[int]) -> int:
        return next((results[i] for i in order if results[i] != UNDECIDED), UNDECIDED)

    return all(
        order.index(j) < order.index(i) for i, required in recorded.needs.items() for j in required
    ) and all(
        outcome(results, order) != RAISED or outcome(results, range(SIZE)) == RAISED
        for results, _ in recorded.rows
    )


@pytest.mark.parametrize("max_exact", [SIZE, 0], ids=["few checks", "many checks"])
@given(recorded=recordings())
def test_the_order_of_a_profile(max_exact: int, recorded: Recorded) -> None:
    """With many checks it can miss the best order, but never does worse than the written one."""
    recording = Recording(every(*make_checks(SIZE, recorded.needs)))
    for results, seconds in recorded.rows:
        recording.add(results, seconds)
    best = recording.best_order(max_exact=max_exact)
    found = seconds_in(best, recorded)
    assert is_safe(best, recorded), f"{best} is not safe"
    assert recording.total_seconds(best) == pytest.approx(found)
    if max_exact:
        orders = [order for order in permutations(range(SIZE)) if is_safe(order, recorded)]
        assert found == pytest.approx(min(seconds_in(order, recorded) for order in orders))
    else:
        assert found <= seconds_in(range(SIZE), recorded) * (1 + 1e-9), f"{best} is slower"


def every_way(left: frozenset[int]) -> Iterator[Stages]:
    """All ways to run these checks one by one or together."""
    if not left:
        yield ()
    for size in range(1, len(left) + 1):
        for stage in combinations(sorted(left), size):
            for rest in every_way(left - set(stage)):
                yield (stage, *rest)


@st.composite
def async_rows(draw: st.DrawFn, needs: Sequence[set[int]]) -> list[Row]:
    """Make up what async checks did, with errors. A check is skipped if what it needs failed."""
    rows = []
    outcomes = st.sampled_from([True, True, False, False, RuntimeError()])
    for _ in range(draw(st.integers(1, 12))):
        results: list[bool | Exception | None] = [draw(outcomes) for _ in needs]
        for i, required in enumerate(needs):
            if any(results[j] is not True for j in required):
                results[i] = None
        rows.append(Row(tuple(results), tuple(0.0 if r is None else draw(COSTS) for r in results)))
    return rows


@pytest.mark.parametrize("decisive", [False, True], ids=["all", "any"])
@given(data=st.data())
def test_the_options_of_an_async_plan(decisive: bool, data: st.DataObject) -> None:
    """The first option costs the least, and the last one is about the fastest."""
    # With any, no check can rely on another one.
    needs: list[set[int]] = [set(), set(), set(), set()]
    if not decisive and data.draw(st.booleans()):
        needs[3] = {0}
    rows = data.draw(async_rows(needs))
    prices = data.draw(st.lists(st.floats(0.1, 10), min_size=SIZE, max_size=SIZE))
    written: Stages = tuple((i,) for i in range(SIZE))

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

    values = [value(stages) for stages in every_way(frozenset(range(SIZE))) if allowed(stages)]
    found = _options(rows, needs, prices, written, decisive, SIZE)
    assert all(allowed(stages) for stages in found), f"one of {found} is not safe"
    fastest, _ = value(found[-1])
    _, cheapest = value(found[0])
    # It leaves out what is less than 1% faster, at each of the four checks.
    assert fastest <= min(seconds for seconds, _ in values) * 1.05, "another way is faster"
    assert cheapest == pytest.approx(min(price for _, price in values))
