import time

import pytest


def test_validate_an_order() -> None:
    # --8<-- [start:define]
    from predicate_profiler import all_of

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def address_valid(order: dict[str, int]) -> bool:
        time.sleep(0.004)  # calls a slow address service
        return order["postcode"] != 0

    def in_stock(order: dict[str, int]) -> bool:
        time.sleep(0.001)  # queries the warehouse
        return order["lines"] < 3

    is_valid = all_of(has_lines, address_valid, in_stock, name="is_valid")

    assert is_valid({"lines": 1, "postcode": 1234})
    assert not is_valid({"lines": 0, "postcode": 1234})
    # --8<-- [end:define]

    sample_orders = [{"lines": n % 5, "postcode": 1234} for n in range(100)]

    # --8<-- [start:profile]
    from predicate_profiler import profile

    result = profile(is_valid, sample_orders)
    print(result)
    # --8<-- [end:profile]
    assert result.best.checks == (has_lines, in_stock, address_valid)

    # --8<-- [start:relations]
    for relation in result.relations:
        print(relation.check, relation.given, relation.fail_rate)
    # --8<-- [end:relations]

    fresh_orders = sample_orders

    # --8<-- [start:compare]
    from predicate_profiler import compare

    timed = compare(is_valid, result.best, fresh_orders)
    assert timed.saving > 0
    # --8<-- [end:compare]


def test_dependencies() -> None:
    # --8<-- [start:after]
    from predicate_profiler import all_of, check

    @check
    def is_number(value: object) -> bool:
        return isinstance(value, int)

    @check(after=is_number)
    def is_positive(value: int) -> bool:
        return value > 0

    is_valid = all_of(is_number, is_positive)

    assert not is_valid("twelve")  # is_positive never sees the text
    # --8<-- [end:after]

    # --8<-- [start:wrong-order]
    with pytest.raises(ValueError, match="is_positive must come after is_number"):
        all_of(is_positive, is_number)
    # --8<-- [end:wrong-order]


def test_any_of_inside_all_of() -> None:
    # --8<-- [start:nested]
    from predicate_profiler import all_of, any_of

    def is_active(user: dict[str, bool]) -> bool:
        return user["active"]

    def is_owner(user: dict[str, bool]) -> bool:
        return user["owner"]

    def is_admin(user: dict[str, bool]) -> bool:
        return user["admin"]

    has_role = any_of(is_owner, is_admin, name="has_role")
    may_edit = all_of(is_active, has_role)

    assert may_edit({"active": True, "owner": False, "admin": True})
    # --8<-- [end:nested]
