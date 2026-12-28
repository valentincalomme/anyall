import json


def test_results_as_data() -> None:
    from predicate_profiler import checks, profile

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def in_stock(order: dict[str, int]) -> bool:
        return order["lines"] < 3

    order_checks = checks(has_lines, in_stock, name="order_checks")
    order = {"lines": 5}

    # --8<-- [start:explain]
    explanation = order_checks(order).explain()

    print(explanation)  # for people
    explanation.to_json()  # for a log or another system
    # --8<-- [end:explain]
    assert json.loads(explanation.to_json())["failed"] == ["in_stock"]

    sample_orders = [{"lines": n % 5} for n in range(100)]

    # --8<-- [start:analyse]
    data = profile(all, order_checks, sample_orders).to_dict()

    both_passed = sum(
        outcome["inputs"]
        for outcome in data["outcomes"]
        if outcome["results"] == ["passed", "passed"]
    )
    # --8<-- [end:analyse]
    assert both_passed == 40
