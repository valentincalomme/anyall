"""Fan out or wait, on a real PostgreSQL database.

Validates made-up orders with four queries, each on its own connection. One plan
trusts the prediction, the other times its best options first. Both are compared
with the written order on fresh orders, with one client and with several at once.

    uv run --group bench benchmarks/postgres.py postgresql://user@localhost/scratch [delay in ms]

The delay is added to every query, to stand in for a database across a network.

This drops and creates tables in a schema called predicate_bench.
"""

import asyncio
import random
import sys

import asyncpg
from results import save

from anyall import aio

SETUP = """
drop schema if exists predicate_bench cascade;
create schema predicate_bench;
set search_path to predicate_bench;
select setseed(0.5);
create table customers as
    select id, random() < 0.97 as active, 500 + random() * 1500 as credit
    from generate_series(1, 5000) id;
alter table customers add primary key (id);
create table movements as
    select 1 + n % 500 as product, (random() * 20 - 9.95)::int as amount
    from generate_series(1, 1500000) n;
create index on movements (product);
create table invoices as
    select 1 + n % 5000 as customer, random() * 20 as amount, random() < 0.5 as paid
    from generate_series(1, 1000000) n;
create index on invoices (customer);
create table payments as
    select 1 + n % 5000 as customer, md5(n::text) as card, random() < 0.0005 as disputed
    from generate_series(1, 1000000) n;
create index on payments (customer);
"""


TIMED = 4000  # half of them for each version
DELAY = float(sys.argv[2]) / 1000 if len(sys.argv) > 2 else 0


def query(name, sql, *keys):
    async def run(order):
        if DELAY:
            await asyncio.sleep(DELAY)
        async with POOL.acquire() as connection:
            return await connection.fetchval(sql, *(order[key] for key in keys))

    run.__name__ = name
    return run


customer_active = query("customer_active", "select active from customers where id = $1", "customer")
no_disputes = query(
    "no_disputes",
    "select not coalesce(bool_or(disputed), false) from payments where customer = $1",
    "customer",
)
within_credit = query(
    "within_credit",
    "select (select coalesce(sum(amount), 0) from invoices where customer = $1 and not paid)"
    " < credit from customers where id = $1",
    "customer",
)
in_stock = query(
    "in_stock", "select sum(amount) >= $2 from movements where product = $1", "product", "quantity"
)
order_checks = aio.checks(
    customer_active, no_disputes, within_credit, in_stock, name="order_checks"
)


def orders(rng, count):
    return [
        {
            "customer": rng.randint(1, 5000),
            "product": rng.randint(1, 500),
            "quantity": rng.randint(1, 200),
        }
        for _ in range(count)
    ]


async def connect():
    """Make the tables, and the connections that the queries use."""
    global POOL
    dsn = sys.argv[1]
    connection = await asyncpg.connect(dsn)
    await connection.execute(SETUP)
    await connection.execute("vacuum analyze")
    await connection.close()
    POOL = await asyncpg.create_pool(
        dsn, min_size=32, max_size=32, server_settings={"search_path": "predicate_bench"}
    )


async def main():
    await connect()
    rng = random.Random(0)
    for order in orders(rng, 300):  # warm up the caches and the connections
        await order_checks(order).explain()
    samples = orders(rng, 1000)
    predicted = await aio.plan(all, order_checks, samples, trials=0)
    for clients in (1, 16):
        plans = {
            "predicted_only": predicted,
            "tried": await aio.plan(all, order_checks, samples, clients=clients),
        }
        print(f"{clients} clients", plans["tried"], sep="\n", end="\n\n")
        measured = {}
        for name, made in plans.items():
            timed = await aio.compare(
                all, order_checks, made.best, orders(rng, TIMED), clients=clients
            )
            print(name, timed, sep="\n", end="\n\n")
            measured[name] = {
                "checks": repr(made.best),
                "written_ms": timed.before * 1000,
                "plan_ms": timed.after * 1000,
            }
        save(
            "postgres",
            f"{DELAY * 1000:g} ms away, {clients} at a time",
            planned=len(samples),
            timed=TIMED // 2,
            **measured,
        )
    await POOL.close()


if __name__ == "__main__":
    asyncio.run(main())
