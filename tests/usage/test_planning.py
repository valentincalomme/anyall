"""Planning checks that cost money."""

from typing import Any


def test_plan_paid_checks() -> None:
    """The small model goes first, and the length of a message turns out to say nothing."""
    model = [{"polite": n % 2 == 0, "on_topic": n % 5 != 0, "text": "x" * n} for n in range(200)]
    messages: list[dict[str, Any]] = model

    # --8<-- [start:plan]
    from anyall import check, checks, plan

    @check(cost=0.010)  # a large language model, in dollars per call
    def on_topic(message: dict[str, Any]) -> bool:
        return bool(message["on_topic"])

    @check(cost=0.001)  # a small one
    def polite(message: dict[str, Any]) -> bool:
        return bool(message["polite"])

    reply_checks = checks(on_topic, polite, name="reply_checks")

    planned = plan(
        all,
        reply_checks,
        messages,
        split={"length": lambda message: len(message["text"])},
        minimise="cost",
    )
    print(planned)
    # --8<-- [end:plan]
    assert "length" not in planned.source
    assert planned.source.index("polite") < planned.source.index("on_topic")

    # --8<-- [start:use]
    if all(planned(messages[0])):  # same answer, fewer paid calls
        print("send it")
    # --8<-- [end:use]
