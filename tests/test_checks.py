"""Tests for `every`, `some` and `check`, and what they refuse."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from anyall import check, every, some


def positive(x: int) -> bool:
    """Stand in for a check that others rely on."""
    return x > 0


def even(x: int) -> bool:
    """Stand in for a check that relies on nothing."""
    return x % 2 == 0


@check(after=positive)
def small(x: int) -> bool:
    """Stand in for a check that relies on another."""
    return x < 10


class TestGroups:
    """`every` and `some` answer like `all` and `any`."""

    @given(st.integers())
    def test_agree_with_all_and_any(self, x: int) -> None:
        """Python has the right answer, so that is what it is compared with."""
        assert every(positive, even, small)(x) is (positive(x) and even(x) and small(x))
        assert some(positive, even)(x) is (positive(x) or even(x))

    def test_stop_at_the_first_check_that_settles_it(self) -> None:
        """A check after that could be slow, or fail on this input."""

        def explode(x: int) -> bool:
            msg = "should not run"
            raise AssertionError(msg)

        assert every(positive, explode)(-1) is False
        assert some(positive, explode)(1) is True

    def test_match_the_builtins_without_any_checks(self) -> None:
        """No checks means that nothing failed, and that nothing passed."""
        assert every()(1) is True
        assert some()(1) is False

    def test_marking_a_check_returns_the_function_itself(self) -> None:
        """So it can still be called and tested as before."""

        def f(x: int) -> int:
            return x

        assert check(f) is f


class TestDependencies:
    """A check never comes before one that it relies on."""

    def test_refuse_an_order_that_breaks_them(self) -> None:
        """The message says which check has to move."""
        with pytest.raises(ValueError, match="small must come after positive"):
            every(small, positive)

    def test_count_through_a_check_that_is_missing(self) -> None:
        """Tiny relies on small, which relies on positive."""

        @check(after=small)
        def tiny(x: int) -> bool:
            return x < 3

        with pytest.raises(ValueError, match="tiny must come after positive"):
            every(tiny, positive)

    def test_are_inherited_by_a_group(self) -> None:
        """Nothing inside the group could run before `positive` either."""
        with pytest.raises(ValueError, match="size must come after positive"):
            every(some(small, even, name="size"), positive)

    def test_refuse_a_check_that_could_never_run(self) -> None:
        """Once `positive` passes, some is done, and `small` needs it to pass."""
        with pytest.raises(ValueError, match="small would never run"):
            some(positive, small)


class TestMistakes:
    """These would otherwise go unnoticed, or give a wrong answer."""

    def test_the_same_check_twice(self) -> None:
        """It would run twice, and have two results."""
        with pytest.raises(ValueError, match="twice"):
            every(even, even)

    def test_an_async_check_that_would_always_pass(self) -> None:
        """A coroutine that nobody awaits counts as true."""

        async def refuses(x: int) -> bool:
            return False

        with pytest.raises(TypeError, match="refuses is async"):
            some(refuses)
