from predicate_profiler import all_of, any_of, check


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


GROUP = all_of(is_number, is_positive, any_of(is_even, is_big, name="shape"), name="good")


def test_shows_every_failure_not_only_the_first() -> None:
    result = GROUP.explain(-3)
    assert not result
    assert result.failed == ["is_positive", "is_even", "is_big"]
    assert str(result).splitlines() == [
        "failed   good",
        "passed     is_number",
        "failed     is_positive",
        "failed     shape",
        "failed       is_even",
        "failed       is_big",
    ]


def test_skips_checks_that_could_not_run_and_reports_errors() -> None:
    result = GROUP.explain("text")
    assert result.passed is False
    assert "not run    is_positive" in str(result)
    assert "error        is_even: TypeError" in str(result)


def test_agrees_with_the_group() -> None:
    for x in range(-5, 120):
        assert bool(GROUP.explain(x)) is GROUP(x)
