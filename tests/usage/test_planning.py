from typing import Any


def test_plan_paid_checks() -> None:
    model = [{"polite": n % 2 == 0, "on_topic": n % 5 != 0, "text": "x" * n} for n in range(200)]
    messages: list[dict[str, Any]] = model

    # --8<-- [start:plan]
    from predicate_profiler import all_of, check, plan

    @check(cost=0.010)  # a large language model, in dollars per call
    def on_topic(message: dict[str, Any]) -> bool:
        return bool(message["on_topic"])

    @check(cost=0.001)  # a small one
    def polite(message: dict[str, Any]) -> bool:
        return bool(message["polite"])

    may_send = all_of(on_topic, polite, name="may_send")

    made = plan(
        may_send,
        messages,
        split_by={"length": lambda message: len(message["text"])},
        minimise="cost",
    )
    print(made)
    # --8<-- [end:plan]
    assert "length" not in made.source
    assert made.source.index("polite") < made.source.index("on_topic")

    # --8<-- [start:use]
    assert made(messages[1]) == may_send(messages[1])  # same answer, fewer paid calls
    # --8<-- [end:use]
