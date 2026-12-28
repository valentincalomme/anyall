import time

import pytest


def test_validate_an_order() -> None:
    # --8<-- [start:define]
    from predicate_profiler import checks

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def address_valid(order: dict[str, int]) -> bool:
        time.sleep(0.004)  # calls a slow address service
        return order["postcode"] != 0

    def in_stock(order: dict[str, int]) -> bool:
        time.sleep(0.001)  # queries the warehouse
        return order["lines"] < 3

    order_checks = checks(has_lines, address_valid, in_stock, name="order_checks")

    order = {"lines": 1, "postcode": 1234}
    assert all(order_checks(order))
    # --8<-- [end:define]

    sample_orders = [{"lines": n % 5, "postcode": 1234} for n in range(100)]

    # --8<-- [start:profile]
    from predicate_profiler import profile

    result = profile(all, order_checks, sample_orders)
    print(result)
    # --8<-- [end:profile]
    assert result.best.parts == (has_lines, in_stock, address_valid)

    # --8<-- [start:relations]
    for relation in result.relations:
        print(relation.check, relation.given, relation.fail_rate)
    # --8<-- [end:relations]

    fresh_orders = sample_orders

    # --8<-- [start:compare]
    from predicate_profiler import compare

    timed = compare(all, order_checks, result.best, fresh_orders)
    assert timed.saving > 0
    # --8<-- [end:compare]


def test_dependencies() -> None:
    # --8<-- [start:after]
    from predicate_profiler import check, checks

    @check
    def is_number(value: object) -> bool:
        return isinstance(value, int)

    @check(after=is_number)
    def is_positive(value: int) -> bool:
        return value > 0

    number_checks = checks(is_number, is_positive)

    assert not all(number_checks("twelve"))  # is_positive never sees the text
    # --8<-- [end:after]

    # --8<-- [start:wrong-order]
    with pytest.raises(ValueError, match="is_positive must come after is_number"):
        checks(is_positive, is_number)
    # --8<-- [end:wrong-order]


def test_any_of_inside_checks() -> None:
    # --8<-- [start:nested]
    from predicate_profiler import any_of, checks

    def is_active(user: dict[str, bool]) -> bool:
        return user["active"]

    def is_owner(user: dict[str, bool]) -> bool:
        return user["owner"]

    def is_admin(user: dict[str, bool]) -> bool:
        return user["admin"]

    has_role = any_of(is_owner, is_admin, name="has_role")
    edit_checks = checks(is_active, has_role)

    assert all(edit_checks({"active": True, "owner": False, "admin": True}))
    # --8<-- [end:nested]
