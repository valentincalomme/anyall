import asyncio


def test_fan_out_or_wait() -> None:
    # --8<-- [start:define]
    from predicate_profiler import async_all, async_checks, check, together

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

    order_checks = async_checks(customer_exists, together(within_credit, in_stock))

    async def accept(order: dict[str, int]) -> bool:
        return await async_all(order_checks(order))

    # --8<-- [end:define]
    good = {"customer": 1, "total": 10, "lines": 1}
    assert asyncio.run(accept(good))

    async def show(order: dict[str, int]) -> list[str]:
        # --8<-- [start:explain]
        results = order_checks(order)
        if not await async_all(results):
            print(await results.explain())
        # --8<-- [end:explain]
        return (await results.explain()).failed

    assert asyncio.run(show({**good, "lines": 5})) == ["in_stock"]

    sample_orders = [{"customer": n % 9, "total": n * 10, "lines": n % 5} for n in range(60)]

    async def suggest() -> None:
        # --8<-- [start:plan]
        from predicate_profiler import async_plan

        made = await async_plan(all, order_checks, sample_orders, max_calls=2.5, clients=4)
        print(made)
        # --8<-- [end:plan]
        assert made.chosen.calls <= 2.5

    asyncio.run(suggest())
