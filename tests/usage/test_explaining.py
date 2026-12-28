def test_explain_a_rejected_order() -> None:
    # --8<-- [start:explain]
    from predicate_profiler import all_of, any_of

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def has_email(order: dict[str, int]) -> bool:
        return "email" in order

    def has_phone(order: dict[str, int]) -> bool:
        return "phone" in order

    reachable = any_of(has_email, has_phone, name="reachable")
    is_valid = all_of(has_lines, reachable, name="is_valid")

    order = {"lines": 0}
    if not is_valid(order):  # stops at the first failure
        print(is_valid.explain(order))  # runs everything
    # --8<-- [end:explain]

    # --8<-- [start:output]
    assert (
        str(is_valid.explain(order))
        == """\
failed   is_valid
failed     has_lines
failed     reachable
failed       has_email
failed       has_phone"""
    )
    # --8<-- [end:output]

    # --8<-- [start:assert]
    order = {"lines": 2, "phone": 5550100}
    assert is_valid.explain(order)  # on failure, pytest shows every check
    # --8<-- [end:assert]
