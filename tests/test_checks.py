import pytest

from anyall import check, every, some


def positive(x: int) -> bool:
    return x > 0


def even(x: int) -> bool:
    return x % 2 == 0


@check(after=positive)
def small(x: int) -> bool:
    return x < 10


@pytest.mark.parametrize("x", range(-3, 14))
def test_groups_agree_with_all_and_any(x: int) -> None:
    assert every(positive, even, small)(x) is (positive(x) and even(x) and small(x))
    assert some(positive, even)(x) is (positive(x) or even(x))


def test_stops_at_the_first_decisive_check() -> None:
    def explode(x: int) -> bool:
        msg = "should not run"
        raise AssertionError(msg)

    assert every(positive, explode)(-1) is False
    assert some(positive, explode)(1) is True


def test_empty_groups_match_the_builtins() -> None:
    assert every()(1) is True
    assert some()(1) is False


def test_check_returns_the_function_itself() -> None:
    def f(x: int) -> int:
        return x

    assert check(f) is f


def test_rejects_an_order_that_breaks_a_dependency() -> None:
    with pytest.raises(ValueError, match="small must come after positive"):
        every(small, positive)


def test_rejects_an_indirect_dependency() -> None:
    @check(after=small)
    def tiny(x: int) -> bool:
        return x < 3

    with pytest.raises(ValueError, match="tiny must come after positive"):
        every(tiny, positive)


def test_a_nested_group_inherits_what_its_checks_need() -> None:
    with pytest.raises(ValueError, match="size must come after positive"):
        every(some(small, even, name="size"), positive)


def test_rejects_duplicates() -> None:
    with pytest.raises(ValueError, match="twice"):
        every(even, even)


def test_rejects_a_check_that_could_never_run() -> None:
    with pytest.raises(ValueError, match="small would never run"):
        some(positive, small)


def test_rejects_async_checks_because_they_would_always_pass() -> None:
    async def refuses(x: int) -> bool:
        return False

    with pytest.raises(TypeError, match="refuses is async"):
        some(refuses)
