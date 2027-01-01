"""Async checks, one by one or together."""

import asyncio


def test_fan_out_or_wait() -> None:
    """Together is faster and makes more calls, and a limit on those decides."""
    # --8<-- [start:define]
    from anyall import aio, check

    async def customer_exists(order: dict[str, int]) -> bool:
        await asyncio.sleep(0.002)  # queries a database
        return order["customer"] > 0

    @check(after=customer_exists)
    async def within_credit(order: dict[str, int]) -> bool:
        await asyncio.sleep(0.002)
        return order["total"] < 1000

    async def in_stock(order: dict[str, int]) -> bool:
        await asyncio.sleep(0.002)
        return order["lines"] < 3

    order_checks = aio.checks(customer_exists, aio.together(within_credit, in_stock))

    async def accept(order: dict[str, int]) -> bool:
        return await aio.all(order_checks(order))

    # --8<-- [end:define]
    good = {"customer": 1, "total": 10, "lines": 1}
    assert asyncio.run(accept(good))

    async def show(order: dict[str, int]) -> list[str]:
        # --8<-- [start:explain]
        results = order_checks(order)
        if not await aio.all(results):
            print(await results.explain())
        # --8<-- [end:explain]
        return (await results.explain()).failed

    assert asyncio.run(show({**good, "lines": 5})) == ["in_stock"]

    sample_orders = [{"customer": n % 9, "total": n * 10, "lines": n % 5} for n in range(60)]

    async def suggest() -> None:
        # --8<-- [start:plan]
        made = await aio.plan(all, order_checks, sample_orders, calls=2.5, clients=4)
        print(made)
        # --8<-- [end:plan]
        assert made.after.calls <= 2.5

    asyncio.run(suggest())

    # --8<-- [start:tune]
    tuned_checks = aio.tune(all, order_checks)

    async def accept_tuned(order: dict[str, int]) -> bool:
        return await aio.all(tuned_checks(order))

    # --8<-- [end:tune]
    assert asyncio.run(accept_tuned(good))
    # --8<-- [start:tune-info]
    print(tuned_checks.info())
    # --8<-- [end:tune-info]
    assert tuned_checks.info().inputs == 1
