"""The code of the tutorial. The sections form one script, from top to bottom."""

from pathlib import Path

import pytest


def test_tutorial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """It runs as one script, in a folder where it can write its files."""
    monkeypatch.chdir(tmp_path)
    # --8<-- [start:orders]
    import random
    from time import sleep

    rng = random.Random(1)

    def new_order() -> dict[str, int]:
        return {
            "lines": rng.choice([0, 1, 1, 2, 2, 3, 4, 5]),
            "customer": rng.choice([0, *range(1, 20)]),  # 0 is not a customer
            "total": rng.randrange(5, 1300),
            "postcode": rng.choice([0, *range(1000, 1050)]),  # 0 does not exist
        }

    # --8<-- [end:orders]

    # --8<-- [start:checks]
    from anyall import check, checks

    def has_lines(order: dict[str, int]) -> bool:
        return order["lines"] > 0

    def address_exists(order: dict[str, int]) -> bool:
        sleep(0.003)  # calls an address service
        return order["postcode"] != 0

    def known_customer(order: dict[str, int]) -> bool:
        sleep(0.0005)  # looks up the customer
        return order["customer"] != 0

    @check(after=known_customer)
    def within_credit(order: dict[str, int]) -> bool:
        sleep(0.0005)  # looks up what the customer still has to pay
        return order["total"] < 1000

    def in_stock(order: dict[str, int]) -> bool:
        sleep(0.001)  # asks the warehouse
        return order["lines"] < 4

    valid = checks(has_lines, address_exists, known_customer, within_credit, in_stock, name="valid")
    # --8<-- [end:checks]

    # --8<-- [start:run]
    order = {"lines": 5, "customer": 7, "total": 1200, "postcode": 1010}

    if all(valid(order)):
        print("accepted")
    else:
        print("rejected")
    # --8<-- [end:run]
    assert not all(valid(order))

    # --8<-- [start:explain]
    results = valid(order)
    if not all(results):
        print(results.explain())
    # --8<-- [end:explain]
    assert results.explain().failed == ["within_credit", "in_stock"]

    # --8<-- [start:profile]
    from anyall import profile

    sample = [new_order() for _ in range(300)]
    result = profile(all, valid, sample)
    print(result)
    # --8<-- [end:profile]
    assert result.best.parts[-1] is address_exists
    assert result.saving > 0.2

    # --8<-- [start:compare]
    from anyall import compare

    faster = result.best
    fresh = [new_order() for _ in range(300)]
    print(compare(all, valid, faster, fresh))
    # --8<-- [end:compare]
    assert all(all(valid(o)) == all(faster(o)) for o in fresh[:50])

    # --8<-- [start:nested]
    from anyall import some

    @check(cost=0.002)  # dollars per call
    def paid_by_card(order: dict[str, int]) -> bool:
        return order["customer"] % 2 == 0  # asks the payment provider

    @check(cost=0.010)
    def passes_screening(order: dict[str, int]) -> bool:
        return order["total"] % 10 != 0  # asks a language model

    @check(cost=0.001)
    def on_account(order: dict[str, int]) -> bool:
        return order["customer"] % 5 == 0  # asks the bookkeeping service

    payment = some(paid_by_card, on_account, name="payment")
    payable = checks(passes_screening, payment, name="payable")
    # --8<-- [end:nested]

    # --8<-- [start:plan]
    from anyall import plan

    planned = plan(all, payable, sample, minimise="cost")
    print(planned)
    # --8<-- [end:plan]
    assert planned.saving > 0.1

    # --8<-- [start:planned]
    if all(planned(order)):
        print("ship it")
    # --8<-- [end:planned]

    # --8<-- [start:tune]
    from anyall import tune

    tuned = tune(all, payable, minimise="cost")

    for _ in range(5000):
        all(tuned(new_order()))
    print(tuned.info())
    # --8<-- [end:tune]
    assert tuned.info().profile.best.parts == (payment, passes_screening)

    # --8<-- [start:json]
    from pathlib import Path

    Path("profile.json").write_text(result.json(indent=2), encoding="utf-8")
    # --8<-- [end:json]


def test_tutorial_async() -> None:
    """The last part is a script of its own, because it starts an event loop."""
    # --8<-- [start:async]
    import asyncio

    from anyall import aio

    async def address_exists(order: dict[str, int]) -> bool:
        await asyncio.sleep(0.003)
        return order["postcode"] != 0

    async def in_stock(order: dict[str, int]) -> bool:
        await asyncio.sleep(0.001)
        return order["lines"] < 4

    async def main() -> None:
        ready = aio.checks(address_exists, in_stock)
        sample = [{"lines": n % 6, "postcode": n % 50} for n in range(100)]

        print(await aio.all(ready(sample[1])))
        print(await aio.plan(all, ready, sample))

    asyncio.run(main())
    # --8<-- [end:async]
