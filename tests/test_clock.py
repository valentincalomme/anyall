"""The other tests rely on the fake clock, so it is tested too."""

import asyncio
import importlib
import pkgutil
import time

import pytest
from clock import Clock

import anyall

real_sleep = time.sleep


def test_sleeping_moves_the_clock(clock: Clock) -> None:
    time.sleep(3600)
    assert clock.now == 3600


def test_tasks_sleep_at_the_same_time(clock: Clock) -> None:
    woke: list[tuple[str, float]] = []

    async def nap(name: str, *naps: float) -> None:
        for seconds in naps:
            await asyncio.sleep(seconds)
            woke.append((name, clock.now))

    async def main() -> None:
        await asyncio.gather(nap("a", 30, 30), nap("b", 10, 40), nap("c", 0))

    asyncio.run(main())
    assert woke == [("c", 0), ("b", 10), ("a", 30), ("b", 50), ("a", 60)]


def test_timeouts_follow_the_clock(clock: Clock) -> None:
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(asyncio.wait_for(asyncio.sleep(1000), 5))
    assert clock.now == 5


def test_threads_still_work() -> None:
    assert asyncio.run(asyncio.to_thread(lambda: "done")) == "done"


def test_the_clock_stands_still_while_a_thread_works(clock: Clock) -> None:
    async def main() -> float:
        nap = asyncio.create_task(asyncio.sleep(10))
        await asyncio.to_thread(real_sleep, 0.05)
        done = clock.now
        await nap
        return done

    assert asyncio.run(main()) == 0
    assert clock.now == 10


def test_every_module_uses_the_clock(clock: Clock) -> None:
    for found in pkgutil.iter_modules(anyall.__path__):
        if found.name == "__main__":
            continue
        names = vars(importlib.import_module(f"anyall.{found.name}"))
        assert names.get("time") is not time, f"{found.name}: import the function from time instead"
        for name in ("perf_counter", "monotonic"):
            assert names.get(name, clock.read) == clock.read, found.name
