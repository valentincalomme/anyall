"""Tests for the results of checks on one input, and their explanation."""

from collections.abc import Callable, Iterable, Iterator
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from anyall import check, checks, every, some, tune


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


def broken(_: object) -> bool:
    """Stand in for a check that can't reach its service."""
    msg = "no connection"
    raise ValueError(msg)


async def is_reachable(_: object) -> bool:
    """Stand in for a check that waits for a service."""
    return False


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
        assert "skipped  shape" in str(results)
        assert repr(results) == "<results of checks: 1 passed, 1 failed, 1 skipped>"

    def test_leaves_out_a_check_if_what_it_relies_on_failed(self) -> None:
        """Without that, an explanation would be full of errors about the same cause."""
        results = number_checks("text")
        assert next(iter(results)) is False
        explanation = results.explain()
        assert "skipped  is_positive" in str(explanation)
        assert "error      is_even: TypeError" in str(explanation)

    def test_names_a_lambda_by_its_place_in_the_code(self) -> None:
        """Lambdas have no name of their own, and several of them would look the same."""
        first = checks(
            lambda x: x > 0,
            lambda x: x > 5,
        )(3).explain()
        names = [part.name for part in first.parts]
        assert all(name.startswith("<lambda> at test_results.py:") for name in names), names
        assert first.failed == names[1:]
        assert len(set(names)) == 2, names


class TestErrors:
    """An error in a check is raised, and never counted as a pass or a failure."""

    def test_are_raised_each_time(self) -> None:
        """Nobody knows whether the check would have passed, so there is no answer."""
        results = checks(is_number, broken)(1)
        with pytest.raises(ValueError, match="no connection"):
            all(results)
        assert results.explain().failed == ["broken"]
        with pytest.raises(ValueError, match="no connection"):
            all(results)

    def test_do_not_change_an_answer_that_was_known(self) -> None:
        """The group passed on its first check, so the error in the second one is harmless."""
        results = checks(some(is_even, broken))(2)
        assert all(results)
        assert "error" in str(results.explain())
        assert all(results)

    @pytest.mark.parametrize("decide", [all, any])
    @pytest.mark.parametrize("tuned", [False, True], ids=["as written", "tuned"])
    def test_do_not_become_an_answer_by_explaining_first(
        self, decide: Callable[[Iterable[object]], bool], tuned: bool
    ) -> None:
        """A later check would settle it, but `decide` never gets that far without `explain`."""
        later = is_even if decide is any else is_big
        written = checks(broken, later)
        results = tune(decide, written, explore=0)(2) if tuned else written(2)
        results.explain()
        with pytest.raises(ValueError, match="no connection"):
            decide(results)

    def test_do_not_make_a_check_run_again(self) -> None:
        """A check that failed once can still cost money, or take long to fail."""
        ran = []

        def paid(_: object) -> bool:
            ran.append("paid")
            msg = "no connection"
            raise ValueError(msg)

        results = checks(paid)(1)
        for _ in range(2):
            with pytest.raises(ValueError, match="no connection"):
                all(results)
        results.explain()
        assert ran == ["paid"]

    @pytest.mark.parametrize("group", [checks, some, every])
    def test_include_an_async_check_in_disguise(self, group: Callable[..., Any]) -> None:
        """A coroutine is true in Python, so forgetting to wait for it looks like a pass."""
        # Only the lambda hides that this check is async.
        # ruff: ignore[unnecessary-lambda]
        hidden = group(lambda x: is_reachable(x))
        with pytest.raises(TypeError, match=r"async; use aio\.checks"):
            all(hidden(1)) if group is checks else hidden(1)

    def test_include_anything_else_that_has_to_be_awaited(self) -> None:
        """Some libraries return an object of their own instead of a coroutine."""

        class Request:
            def __await__(self) -> Iterator[None]:
                yield

        with pytest.raises(TypeError, match=r"async; use aio\.checks"):
            all(checks(lambda _: Request())(1))
