import random
import time
from collections.abc import Sequence
from itertools import permutations
from typing import Any

import pytest

from anyall import _profile, check, checks, compare, every, profile
from anyall._checks import Predicate
from anyall._profile import DECIDED, RAISED, SKIPPED, UNDECIDED, Recording


def make_checks(count: int, needs: dict[int, list[int]] | None = None) -> list[Predicate]:
    """Checks named c0, c1, ... Only their identity matters: results are fed in."""
    checks: list[Predicate] = []
    for i in range(count):

        def f(x: object) -> bool:
            return True

        f.__name__ = f"c{i}"
        checks.append(check(after=[checks[j] for j in (needs or {}).get(i, ())])(f))
    return checks


Row = tuple[list[int], list[float]]


def replay(rows: list[Row], order: Sequence[int]) -> float:
    """Straightforward simulation, to compare the merged version against."""
    total = 0.0
    for results, seconds in rows:
        for i in order:
            total += seconds[i]
            if results[i] != UNDECIDED:
                break
    return total


def outcome(results: list[int], order: Sequence[int]) -> int:
    return next((results[i] for i in order if results[i] != UNDECIDED), UNDECIDED)


@pytest.mark.parametrize("seed", range(30))
def test_best_order_matches_brute_force(seed: int) -> None:
    rng = random.Random(seed)
    needs: dict[int, list[int]] = {3: [0], 4: [1]} if seed % 2 else {}
    raising = seed % 3 == 0
    recording = Recording(every(*make_checks(5, needs)))
    rates = [rng.random() * 0.6 for _ in range(5)]
    costs = [rng.expovariate(1) for _ in range(5)]
    rows: list[Row] = []
    for _ in range(200):
        shared = rng.random()  # makes failures correlated
        results = [
            DECIDED if (shared + rng.random()) / 2 < rates[i] else UNDECIDED for i in range(5)
        ]
        if raising and rng.random() < 0.05:
            results[2] = RAISED
        for i, required in needs.items():
            if any(results[j] != UNDECIDED for j in required):
                results[i] = SKIPPED
        seconds = [
            0.0 if r == SKIPPED else costs[i] * rng.uniform(0.5, 1.5) for i, r in enumerate(results)
        ]
        rows.append((results, seconds))
        recording.add(results, seconds)

    written = range(5)

    def allowed(order: Sequence[int]) -> bool:
        in_order = all(
            order.index(j) < order.index(i) for i, required in needs.items() for j in required
        )
        no_new_errors = all(
            outcome(r, order) != RAISED or outcome(r, written) == RAISED for r, _ in rows
        )
        return in_order and no_new_errors

    fastest = min(replay(rows, o) for o in permutations(written) if allowed(o))
    best = recording.best_order()
    assert allowed(best)
    assert recording.total_seconds(best) == pytest.approx(fastest)
    assert replay(rows, best) == pytest.approx(fastest)


def test_uses_correlation_not_just_rates() -> None:
    # c1 has a better rate than c2, but only fails where c0 already failed.
    recording = Recording(every(*make_checks(3)))
    for i in range(100):
        recording.add(
            [
                DECIDED if i < 50 else UNDECIDED,
                DECIDED if i < 40 else UNDECIDED,
                DECIDED if i >= 80 else UNDECIDED,
            ],
            [1.0, 1.5, 1.5],
        )
    assert recording.best_order() == (0, 2, 1)


def test_does_not_suggest_an_order_that_raises_more() -> None:
    recording = Recording(every(*make_checks(2)))
    for _ in range(10):
        recording.add([DECIDED, RAISED], [100.0, 1.0])
    assert recording.best_order() == (0, 1)


def test_greedy_respects_dependencies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(_profile, "MAX_EXACT_CHECKS", 2)
    recording = Recording(every(*make_checks(4, {3: [1]})))
    for i in range(100):
        failing = i % 4
        recording.add(
            [
                DECIDED if j == failing else (SKIPPED if j == 3 and failing == 1 else UNDECIDED)
                for j in range(4)
            ],
            [8.0, 4.0, 2.0, 0.0 if failing == 1 else 1.0],
        )
    order = recording.best_order()
    assert order[0] == 2
    assert order.index(1) < order.index(3)


def test_profile_runs_every_check_but_not_past_a_failed_dependency() -> None:
    seen: list[tuple[str, Any]] = []

    @check
    def is_int(x: Any) -> bool:
        seen.append(("is_int", x))
        return isinstance(x, int)

    @check(after=is_int)
    def positive(x: Any) -> bool:
        seen.append(("positive", x))
        return bool(x > 0)

    @check
    def truthy(x: Any) -> bool:
        seen.append(("truthy", x))
        return bool(x)

    profile(all, checks(is_int, positive, truthy), ["a", 0])
    assert sorted(seen, key=str) == [
        ("is_int", "a"),
        ("is_int", 0),
        ("positive", 0),
        ("truthy", "a"),
        ("truthy", 0),
    ]


def test_shared_work_is_not_charged_to_one_check() -> None:
    def first(item: dict[str, bool]) -> bool:
        return load(item)

    def second(item: dict[str, bool]) -> bool:
        return load(item)

    def load(item: dict[str, bool]) -> bool:
        if "loaded" not in item:
            time.sleep(0.001)
            item["loaded"] = True
        return True

    one, two = _profile.record(every(first, second), ({} for _ in range(200))).stats()
    assert one.mean + two.mean == pytest.approx(0.001)
    assert one.mean == pytest.approx(two.mean, rel=0.2)


def test_compare_gives_each_input_to_one_group() -> None:
    seen: list[tuple[str, int]] = []

    def slow(x: int) -> bool:
        seen.append(("slow", x))
        time.sleep(0.002)
        return True

    def fast(x: int) -> bool:
        seen.append(("fast", x))
        return True

    result = compare(all, checks(slow), checks(fast), range(4))
    assert seen == [("slow", 0), ("fast", 1), ("slow", 2), ("fast", 3)]
    assert result.before == pytest.approx(0.002)
    assert result.after == 0
    assert "100% less time" in str(result)


def test_compare_needs_two_inputs() -> None:
    with pytest.raises(ValueError, match="at least two"):
        compare(all, checks(), checks(), [1])


def test_suggested_group_gives_the_same_answers() -> None:
    def slow_never_decides(x: int) -> bool:
        time.sleep(0.001)
        return x < 0

    def fast_often_decides(x: int) -> bool:
        return x % 2 == 0

    group = checks(slow_never_decides, fast_often_decides, name="either")
    result = profile(any, group, range(20))
    assert result.best.parts == (fast_often_decides, slow_never_decides)
    assert result.saving == pytest.approx(0.5)
    assert [any(group(x)) for x in range(20)] == [any(result.best(x)) for x in range(20)]
    assert "suggested: checks(fast_often_decides, slow_never_decides)" in str(result)


@pytest.mark.parametrize(
    ("seconds", "warns"),
    [pytest.param(1e-6, True, id="microseconds"), pytest.param(1e-3, False, id="milliseconds")],
)
def test_report_warns_when_checks_itself_costs_more_than_it_saves(
    seconds: float, warns: bool
) -> None:
    def passes(x: int) -> bool:
        time.sleep(seconds)
        return True

    def fails(x: int) -> bool:
        return False

    report = str(profile(all, checks(passes, fails), range(4)))
    assert "suggested: checks(fails, passes)" in report
    assert ("checks() itself adds" in report) is warns, report


def test_report_mentions_errors() -> None:
    def broken(x: int) -> bool:
        raise RuntimeError

    assert "broken raised an error on 3 of 3 inputs" in str(profile(all, checks(broken), range(3)))


def test_no_samples() -> None:
    result = profile(all, checks(*make_checks(2)), [])
    assert result.saving == 0
    assert "the current one" in str(result)


def test_relations_show_how_one_result_predicts_another() -> None:
    recording = Recording(every(*make_checks(2)))
    for i in range(100):
        fails = DECIDED if i < 40 else UNDECIDED
        recording.add([fails, fails], [1.0, 1.0])
    strongest = recording.relations()[0]
    assert (strongest.passed, strongest.fails) == (False, 1.0)
    assert strongest.usual == pytest.approx(0.4)
    assert "fails 100% of the time (40% overall, 40 inputs)" in str(strongest)
    assert len(recording.relations(min_inputs=50)) == 2


def test_independent_checks_have_no_relations() -> None:
    recording = Recording(every(*make_checks(2)))
    for i in range(400):
        recording.add(
            [DECIDED if i % 2 else UNDECIDED, DECIDED if i % 4 < 2 else UNDECIDED], [1, 1]
        )
    assert recording.relations() == []


def test_refuses_anything_but_all_and_any() -> None:
    with pytest.raises(TypeError, match="builtin all or any"):
        # The type checker already refuses this mistake, but not everyone uses one.
        # ty: ignore[invalid-argument-type]
        profile(sum, checks(), [])
