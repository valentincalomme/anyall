"""Does self-tuning follow a PostgreSQL database that moves closer and gets busier?

One set of self-tuning checks goes through all phases, and keeps what it learned.
It is compared with the written order, and with a plan made for each phase. The
versions run after each other, because at the same time they would slow each
other down.

    uv run --group bench benchmarks/async_drift.py postgresql://user@localhost/scratch

This drops and creates tables in a schema called predicate_bench.
"""

import asyncio
import random
from time import perf_counter

import postgres
from postgres import order_checks, orders
from results import save

from anyall import aio

PHASES = [  # delay per query in ms, orders at a time, orders per version
    (5, 1, 2000),
    (5, 16, 8000),
    (0, 16, 8000),
    (0, 1, 4000),
]


async def mean_ms(version, items, clients):
    spent, queue = 0.0, iter(items)

    async def client():
        nonlocal spent
        for item in queue:
            start = perf_counter()
            await aio.all(version(item))
            spent += perf_counter() - start

    await asyncio.gather(*(client() for _ in range(clients)))
    return spent / len(items) * 1000


async def main():
    await postgres.connect()
    rng = random.Random(0)
    await mean_ms(order_checks, orders(rng, 300), 16)  # warm up
    tuned = aio.tune(all, order_checks, parallel=4)
    for delay, clients, count in PHASES:
        postgres.DELAY = delay / 1000
        planned = await aio.plan(all, order_checks, orders(rng, 600), clients=clients)
        items = orders(rng, count)
        half = count // 2
        print(f"--- {delay} ms away, {clients} at a time")
        measured = {
            "written_ms": await mean_ms(order_checks, items[half:], clients),
            "plan_ms": await mean_ms(planned.best, items[half:], clients),
            "first_half_ms": await mean_ms(tuned, items[:half], clients),
            "second_half_ms": await mean_ms(tuned, items[half:], clients),
        }
        for name, mean in measured.items():
            print(f"{name:15} {mean:6.2f}")
        save("async_drift", f"{delay} ms away, {clients} at a time", orders=count, **measured)
        print(f"plan: {planned.best!r}", tuned.info(), sep="\n", end="\n\n", flush=True)
    await postgres.POOL.close()


if __name__ == "__main__":
    asyncio.run(main())
