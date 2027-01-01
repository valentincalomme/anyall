from collections.abc import Callable, Iterable
from typing import Any

import pytest

from anyall import check, checks, every, some, tune


@check
def is_number(x: object) -> bool:
    return isinstance(x, int)


@check(after=is_number)
def is_positive(x: int) -> bool:
    return x > 0


def is_even(x: int) -> bool:
    return x % 2 == 0


def is_big(x: int) -> bool:
    return x > 100


number_checks = checks(is_number, is_positive, some(is_even, is_big, name="shape"))


def counted(ran: list[str], name: str, result: bool) -> Callable[[object], bool]:
    def run(_: object) -> bool:
        ran.append(name)
        return result

    run.__name__ = name
    return run


@pytest.mark.parametrize("x", range(-5, 120))
def test_agrees_with_plain_expressions(x: int) -> None:
    plain = [is_number(x), is_positive(x), is_even(x) or is_big(x)]
    assert all(number_checks(x)) is all(plain)
    assert any(number_checks(x)) is any(plain)
    assert list(number_checks(x)) == plain


def test_runs_only_what_is_asked_for_and_never_twice() -> None:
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


def test_shows_every_failure_not_only_the_first() -> None:
    explanation = number_checks(-3).explain()
    assert explanation.failed == ["is_positive", "is_even", "is_big"]
    assert str(explanation).splitlines() == [
        "passed   is_number",
        "failed   is_positive",
        "failed   shape",
        "failed     is_even",
        "failed     is_big",
    ]


def test_showing_the_results_runs_nothing() -> None:
    results = number_checks(-3)
    assert not all(results)
    assert "skipped  shape" in str(results)
    assert repr(results) == "<results of checks: 1 passed, 1 failed, 1 skipped>"


def test_a_check_does_not_run_without_what_it_relies_on() -> None:
    results = number_checks("text")
    assert next(iter(results)) is False
    explanation = results.explain()
    assert "skipped  is_positive" in str(explanation)
    assert "error      is_even: TypeError" in str(explanation)


def test_an_error_is_raised_and_never_counted_as_a_pass() -> None:
    def broken(x: object) -> bool:
        msg = "no connection"
        raise RuntimeError(msg)

    results = checks(is_number, broken)(1)
    with pytest.raises(RuntimeError):
        all(results)
    assert results.explain().failed == ["broken"]
    with pytest.raises(RuntimeError):
        all(results)


def test_results_are_not_an_answer_by_themselves() -> None:
    with pytest.raises(TypeError, match=r"all\(\) or any\(\)"):
        bool(number_checks(1))
    with pytest.raises(TypeError, match=r"all\(\) or any\(\)"):
        bool(number_checks(1).explain())


def test_explaining_an_error_that_does_not_matter_keeps_the_answer() -> None:
    def broken(_: object) -> bool:
        raise ValueError

    results = checks(some(is_even, broken))(2)
    assert all(results)
    assert "error" in str(results.explain())
    assert all(results)


async def is_reachable(_: object) -> bool:
    return False


def broken(_: object) -> bool:
    msg = "no connection"
    raise ValueError(msg)


@pytest.mark.parametrize("decide", [all, any])
@pytest.mark.parametrize("tuned", [False, True], ids=["as written", "tuned"])
def test_explaining_first_does_not_turn_an_error_into_an_answer(
    decide: Callable[[Iterable[object]], bool], tuned: bool
) -> None:
    """A later check would settle it, but `decide` never gets that far without `explain`."""
    later = is_even if decide is any else is_big
    written = checks(broken, later)
    results = tune(decide, written, explore=0)(2) if tuned else written(2)
    results.explain()
    with pytest.raises(ValueError, match="no connection"):
        decide(results)


def test_a_check_that_raised_an_error_does_not_run_again() -> None:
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
def test_an_async_check_in_disguise_never_counts_as_a_pass(group: Callable[..., Any]) -> None:
    """A coroutine is true in Python, so forgetting to wait for it looks like a pass."""
    # Only the lambda hides that this check is async.
    # ruff: ignore[unnecessary-lambda]
    hidden = group(lambda x: is_reachable(x))
    with pytest.raises(TypeError, match=r"async; use aio\.checks"):
        all(hidden(1)) if group is checks else hidden(1)


def test_a_lambda_is_shown_by_its_place_in_the_code() -> None:
    """Lambdas have no name of their own, and several of them would look the same."""
    first = checks(
        lambda x: x > 0,
        lambda x: x > 5,
    )(3).explain()
    names = [part.name for part in first.parts]
    assert all(name.startswith("<lambda> at test_results.py:") for name in names), names
    assert first.failed == names[1:]
    assert len(set(names)) == 2, names
