"""Tests for the results of checks on one input, and their explanation."""

from collections.abc import Callable

import pytest
from hypothesis import given
from hypothesis import strategies as st

from anyall import check, checks, some


@check
def is_number(x: object) -> bool:
    """Stand in for a check that others rely on."""
    return isinstance(x, int)


@check(after=is_number)
def is_positive(x: int) -> bool:
    """Stand in for a check that fails with an error on text."""
    return x > 0


def is_even(x: int) -> bool:
    """Stand in for a check that is cheap."""
    return x % 2 == 0


def is_big(x: int) -> bool:
    """Stand in for a check that rarely passes."""
    return x > 100


number_checks = checks(is_number, is_positive, some(is_even, is_big, name="shape"))


def counted(ran: list[str], name: str, result: bool) -> Callable[[object], bool]:
    """Make a check that notes in `ran` that it ran."""

    def run(_: object) -> bool:
        ran.append(name)
        return result

    run.__name__ = name
    return run


class TestAnswers:
    """`all` and `any` get the answer that plain Python gives."""

    @given(st.integers())
    def test_agree_with_plain_expressions(self, x: int) -> None:
        """Python has the right answer, so that is what it is compared with."""
        plain = [is_number(x), is_positive(x), is_even(x) or is_big(x)]
        assert all(number_checks(x)) is all(plain)
        assert any(number_checks(x)) is any(plain)
        assert list(number_checks(x)) == plain

    def test_run_only_what_is_asked_for_and_never_twice(self) -> None:
        """A check can cost money, so its result is kept for the explanation."""
        ran: list[str] = []
        good, bad, last = (counted(ran, n, n != "bad") for n in ("good", "bad", "last"))
        results = checks(good, bad, last)(None)
        assert ran == []
        assert not all(results)
        assert ran == ["good", "bad"]
        assert any(results)
        assert results.explain().failed == ["bad"]
        assert ran == ["good", "bad", "last"]
        assert list(results) == [True, False, True]
        assert ran == ["good", "bad", "last"]

    def test_need_all_or_any(self) -> None:
        """`if my_checks(item):` would always be true, so it is an error."""
        with pytest.raises(TypeError, match=r"all\(\) or any\(\)"):
            bool(number_checks(1))
        with pytest.raises(TypeError, match=r"all\(\) or any\(\)"):
            bool(number_checks(1).explain())


class TestExplanation:
    """An explanation shows what every check returned."""

    def test_shows_every_failure_not_only_the_first(self) -> None:
        """With `all`, you would fix one mistake to run into the next."""
        explanation = number_checks(-3).explain()
        assert explanation.failed == ["is_positive", "is_even", "is_big"]
        assert str(explanation).splitlines() == [
            "passed   is_number",
            "failed   is_positive",
            "failed   shape",
            "failed     is_even",
            "failed     is_big",
        ]

    def test_is_not_needed_to_print_the_results(self) -> None:
        """Printing in a debugger must not call a service."""
        results = number_checks(-3)
        assert not all(results)
        assert "skipped  shape" in repr(results)

    def test_leaves_out_a_check_if_what_it_relies_on_failed(self) -> None:
        """Without that, an explanation would be full of errors about the same cause."""
        results = number_checks("text")
        assert next(iter(results)) is False
        explanation = results.explain()
        assert "skipped  is_positive" in str(explanation)
        assert "error      is_even: TypeError" in str(explanation)


class TestErrors:
    """An error in a check is raised, and never counted as a pass or a failure."""

    def test_are_raised_each_time(self) -> None:
        """Nobody knows whether the check would have passed, so there is no answer."""

        def broken(x: object) -> bool:
            msg = "no connection"
            raise RuntimeError(msg)

        results = checks(is_number, broken)(1)
        with pytest.raises(RuntimeError):
            all(results)
        assert results.explain().failed == ["broken"]
        with pytest.raises(RuntimeError):
            all(results)

    def test_do_not_change_an_answer_that_was_known(self) -> None:
        """The group passed on its first check, so the error in the second one is harmless."""

        def broken(_: object) -> bool:
            raise ValueError

        results = checks(some(is_even, broken))(2)
        assert all(results)
        assert "error" in str(results.explain())
        assert all(results)
