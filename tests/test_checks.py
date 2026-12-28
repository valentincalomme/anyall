import pytest

from predicate_profiler import all_of, any_of, check


def positive(x: int) -> bool:
    return x > 0


def even(x: int) -> bool:
    return x % 2 == 0


@check(after=positive)
def small(x: int) -> bool:
    return x < 10


@pytest.mark.parametrize("x", range(-3, 14))
def test_groups_agree_with_all_and_any(x: int) -> None:
    assert all_of(positive, even, small)(x) is (positive(x) and even(x) and small(x))
    assert any_of(positive, even)(x) is (positive(x) or even(x))


def test_stops_at_the_first_decisive_check() -> None:
    def explode(x: int) -> bool:
        raise AssertionError("should not run")

    assert all_of(positive, explode)(-1) is False
    assert any_of(positive, explode)(1) is True


def test_empty_groups_match_the_builtins() -> None:
    assert all_of()(1) is True
    assert any_of()(1) is False


def test_check_returns_the_function_itself() -> None:
    def f(x: int) -> int:
        return x

    assert check(f) is f


def test_rejects_an_order_that_breaks_a_dependency() -> None:
    with pytest.raises(ValueError, match="small must come after positive"):
        all_of(small, positive)


def test_rejects_an_indirect_dependency() -> None:
    @check(after=small)
    def tiny(x: int) -> bool:
        return x < 3

    with pytest.raises(ValueError, match="tiny must come after positive"):
        all_of(tiny, positive)


def test_a_nested_group_inherits_what_its_checks_need() -> None:
    with pytest.raises(ValueError, match="size must come after positive"):
        all_of(any_of(small, even, name="size"), positive)


def test_rejects_duplicates() -> None:
    with pytest.raises(ValueError, match="twice"):
        all_of(even, even)


def test_rejects_a_check_that_could_never_run() -> None:
    with pytest.raises(ValueError, match="small would never run"):
        any_of(positive, small)


def test_rejects_async_checks_because_they_would_always_pass() -> None:
    async def refuses(x: int) -> bool:
        return False

    with pytest.raises(TypeError, match="refuses is async"):
        any_of(refuses)
