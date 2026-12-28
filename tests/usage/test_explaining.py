def test_explain_a_rejected_order() -> None:
    # --8<-- [start:explain]
    from predicate_profiler import any_of, checks

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def has_email(order: dict[str, int]) -> bool:
        return "email" in order

    def has_phone(order: dict[str, int]) -> bool:
        return "phone" in order

    order_checks = checks(has_lines, any_of(has_email, has_phone, name="reachable"))

    results = order_checks({"lines": 0})
    if not all(results):  # stops at the first failure
        print(results.explain())  # runs only what is left
    # --8<-- [end:explain]

    # --8<-- [start:output]
    assert (
        str(results.explain())
        == """\
failed   has_lines
failed   reachable
failed     has_email
failed     has_phone"""
    )
    # --8<-- [end:output]

    # --8<-- [start:assert]
    results = order_checks({"lines": 2, "phone": 5550100})
    assert all(results), results.explain()
    # --8<-- [end:assert]
