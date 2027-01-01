"""Tests for measuring checks, and suggesting an order for them."""

import time
from typing import Any

import pytest

from anyall import _profile, check, checks, compare, every, profile
from anyall._profile import DECIDED, RAISED, SKIPPED, UNDECIDED, Recording
from tests.helpers import make_checks


class TestBestOrder:
    """The suggested order is the fastest one that is safe."""

    def test_uses_how_results_go_together(self) -> None:
        """Rates alone suggest c1, but it only fails where c0 already failed."""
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

    def test_raises_no_new_errors(self) -> None:
        """The cheaper check raises where the other one stops, so it stays behind it."""
        recording = Recording(every(*make_checks(2)))
        for _ in range(10):
            recording.add([DECIDED, RAISED], [100.0, 1.0])
        assert recording.best_order() == (0, 1)

    def test_respects_dependencies_with_many_checks(
        self,
    ) -> None:
        """Trying every order takes too long then, so it picks one check at a time."""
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
        order = recording.best_order(max_exact=2)
        assert order[0] == 2
        assert order.index(1) < order.index(3)

    def test_gives_the_same_answers(self) -> None:
        """This is also about a group for any, where the check that passes goes first."""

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


class TestMeasuring:
    """Every check runs on every input, and gets the time that it took."""

    def test_runs_every_check_but_not_past_a_failed_dependency(self) -> None:
        """A check that needs a number would raise an error on text."""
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

    def test_does_not_charge_shared_work_to_one_check(self) -> None:
        """The check that runs first loads the data for both, so the order is random."""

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

    def test_counts_the_inputs_with_the_same_results(self) -> None:
        """The most common outcome comes first."""
        both = checks(lambda x: x > 0, lambda x: x > 7)
        outcomes = profile(all, both, range(10)).outcomes
        assert [(outcome.results, outcome.inputs) for outcome in outcomes] == [
            (("passed", "failed"), 7),
            (("passed", "passed"), 2),
            (("failed", "failed"), 1),
        ]

    def test_without_inputs_suggests_nothing(self) -> None:
        """There is nothing to divide by then."""
        result = profile(all, checks(*make_checks(2)), [])
        assert result.saving == 0
        assert "the current one" in str(result)

    def test_refuses_anything_but_all_and_any(self) -> None:
        """Another function would silently be treated as one of them."""
        with pytest.raises(TypeError, match="builtin all or any"):
            # The type checker already refuses this mistake, but not everyone uses one.
            # ty: ignore[invalid-argument-type]
            profile(sum, checks(), [])


class TestCompare:
    """Two versions are timed as they run in production."""

    def test_gives_each_input_to_one_version(self) -> None:
        """The second version can't profit from what the first one loaded."""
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

    def test_needs_an_input_for_each(self) -> None:
        """One input would leave the second version without a time."""
        with pytest.raises(ValueError, match="at least two"):
            compare(all, checks(), checks(), [1])


class TestRelations:
    """A profile shows how the result of one check predicts another."""

    def test_show_what_follows_from_a_result(self) -> None:
        """Both checks fail on the same inputs, so after one you know the other."""
        recording = Recording(every(*make_checks(2)))
        for i in range(100):
            fails = DECIDED if i < 40 else UNDECIDED
            recording.add([fails, fails], [1.0, 1.0])
        strongest = recording.relations()[0]
        assert (strongest.passed, strongest.fails) == (False, 1.0)
        assert strongest.usual == pytest.approx(0.4)
        assert "fails 100% of the time (40% overall, 40 inputs)" in str(strongest)
        assert len(recording.relations(min_inputs=50)) == 2

    def test_are_empty_for_independent_checks(self) -> None:
        """Every combination is as common as expected, so there is nothing to tell."""
        recording = Recording(every(*make_checks(2)))
        for i in range(400):
            recording.add(
                [DECIDED if i % 2 else UNDECIDED, DECIDED if i % 4 < 2 else UNDECIDED], [1, 1]
            )
        assert recording.relations() == []

    def test_are_part_of_a_profile(self) -> None:
        """The report shows them, and so does the attribute."""
        both = checks(lambda x: x < 50, lambda x: x < 51)
        [first, *_] = profile(all, both, range(100)).relations
        assert first.fails == 1


class TestReport:
    """A profile warns about what needs attention."""

    def test_mentions_errors(self) -> None:
        """Errors are easy to miss, because the profile goes on after them."""

        def broken(x: int) -> bool:
            raise RuntimeError

        assert "broken raised an error on 3 of 3 inputs" in str(
            profile(all, checks(broken), range(3))
        )

    @pytest.mark.parametrize(
        ("seconds", "warns"),
        [pytest.param(1e-6, True, id="microseconds"), pytest.param(1e-3, False, id="milliseconds")],
    )
    def test_warns_when_checks_itself_costs_more_than_it_saves(
        self, seconds: float, warns: bool
    ) -> None:
        """Then `and` in the better order is faster than using this package."""

        def passes(x: int) -> bool:
            time.sleep(seconds)
            return True

        def fails(x: int) -> bool:
            return False

        report = str(profile(all, checks(passes, fails), range(4)))
        assert "suggested: checks(fails, passes)" in report
        assert ("checks() itself adds" in report) is warns, report
