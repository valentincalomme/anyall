"""The other tests rely on the fake clock, so it is tested too."""

import asyncio
import importlib
import pkgutil
import time

import pytest

import anyall
from tests.clock import Clock

real_sleep = time.sleep


class TestSleeping:
    """Sleeping takes no real time, and moves the clock."""

    def test_moves_the_clock(self, clock: Clock) -> None:
        """An hour passes at once."""
        time.sleep(3600)
        assert clock.now == 3600

    def test_happens_at_the_same_time_in_tasks(self, clock: Clock) -> None:
        """Each task wakes up at its own time, and in the right order."""
        woke: list[tuple[str, float]] = []

        async def nap(name: str, *naps: float) -> None:
            for seconds in naps:
                await asyncio.sleep(seconds)
                woke.append((name, clock.now))

        async def main() -> None:
            await asyncio.gather(nap("a", 30, 30), nap("b", 10, 40), nap("c", 0))

        asyncio.run(main())
        assert woke == [("c", 0), ("b", 10), ("a", 30), ("b", 50), ("a", 60)]

    def test_is_cut_short_by_a_timeout(self, clock: Clock) -> None:
        """A timeout that waits for real would never come."""
        with pytest.raises(asyncio.TimeoutError):
            asyncio.run(asyncio.wait_for(asyncio.sleep(1000), 5))
        assert clock.now == 5


class TestThreads:
    """Work in another thread takes real time, but none on the clock."""

    def test_still_work(self) -> None:
        """The loop has to wait for the thread, although nothing else is left to do."""
        assert asyncio.run(asyncio.to_thread(lambda: "done")) == "done"

    def test_do_not_move_the_clock(self, clock: Clock) -> None:
        """Otherwise a timeout could pass while the thread is still busy."""

        async def main() -> float:
            nap = asyncio.create_task(asyncio.sleep(10))
            await asyncio.to_thread(real_sleep, 0.05)
            done = clock.now
            await nap
            return done

        assert asyncio.run(main()) == 0
        assert clock.now == 10


class TestCoverage:
    """No module escapes from the fake clock."""

    def test_every_module_uses_the_clock(self, clock: Clock) -> None:
        """A module that imports `time` itself would measure real time, and its tests could fail."""
        for found in pkgutil.iter_modules(anyall.__path__):
            if found.name == "__main__":
                continue
            names = vars(importlib.import_module(f"anyall.{found.name}"))
            assert names.get("time") is not time, (
                f"{found.name}: import the function from time instead"
            )
            for name in ("perf_counter", "monotonic"):
                assert names.get(name, clock.read) == clock.read, found.name
