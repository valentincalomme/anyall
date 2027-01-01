"""Whatever order checks run in, the answer stays the same."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from anyall import every, plan, profile, some, tune
from anyall._checks import name_of
from tests.properties.cases import (
    Case,
    answer,
    assert_never_wrong,
    assert_right,
    cases,
    in_plain_python,
)


class TestWrittenOrder:
    """Without any measuring, the checks do what the same code in plain Python does."""

    @given(cases())
    def test_gives_the_answer_of_plain_python(self, case: Case) -> None:
        """Results are made one at a time here, which must not show."""
        for item in case.items:
            assert answer(case.decide, case.written, item) == in_plain_python(case, item), item
        assert case.too_early == [], "a check ran before what it relies on had passed"

    @given(cases())
    def test_keeps_its_answer_after_an_explanation(self, case: Case) -> None:
        """Explaining runs more checks, and what they return must not matter any more."""
        for item in case.items:
            results = case.written(item)
            before = answer(case.decide, lambda _, results=results: results, item)
            results.explain()
            after = answer(case.decide, lambda _, results=results: results, item)
            assert after == before, item
            assert_right(case, after, item)
        assert case.too_early == [], "a check ran before what it relies on had passed"


class TestMeasuredOrder:
    """A better order is no use if it gives another answer."""

    @given(cases())
    def test_of_a_profile(self, case: Case) -> None:
        """On the samples it was made from, it has no new errors either."""
        best = profile(case.decide, case.written, case.samples).best
        assert_never_wrong(case, best)
        for item in case.samples:
            if (before := in_plain_python(case, item)) != "error":
                assert answer(case.decide, best, item) is before, item

    @given(cases())
    def test_of_a_plan_and_its_source(self, case: Case) -> None:
        """People copy the source into their own code, so it has to be right too."""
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


class TestSelfTuning:
    """The order changes while the program runs, and nobody should notice."""

    @pytest.mark.parametrize("rate", [0.0, 1.0], ids=["usual", "explored"])
    @given(case=cases(), data=st.data())
    def test_in_any_order(self, rate: float, case: Case, data: st.DataObject) -> None:
        """The order can be any that it may ever choose, also one that is slow."""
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

    @given(cases())
    def test_while_it_learns(self, case: Case) -> None:
        """Exploring, learning and changing the order all happen between two inputs."""
        tuned = tune(case.decide, case.written, window=50, gain=0)
        for item in (case.samples * 100)[:100] + case.items:
            tuned._rate = 1.0
            if (before := in_plain_python(case, item)) != "error":
                assert answer(case.decide, tuned, item) is before, item
        assert case.too_early == [], "a check ran before what it relies on had passed"
