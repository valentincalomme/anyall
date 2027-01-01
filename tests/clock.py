"""Time that only moves when a test says so."""

from __future__ import annotations

import asyncio
import selectors
from collections.abc import Callable
from concurrent.futures import Executor
from selectors import SelectorKey
from typing import Any


class Clock:
    """Stands in for `perf_counter`, `monotonic` and `sleep`. Code itself takes no time."""

    def __init__(self) -> None:
        """Start at zero, so that a test can compare with plain numbers."""
        self.now = 0.0

    def read(self) -> float:
        """What the clock says now."""
        return self.now

    def sleep(self, seconds: float) -> None:
        """Move the clock forward, without waiting."""
        self.now += seconds

    def loop(self) -> asyncio.AbstractEventLoop:
        """An event loop in which `asyncio.sleep` and timeouts move this clock instead of waiting.

        The clock stands still while another thread works, so that work takes no time and a
        timeout never passes before it is done.
        """
        return _Loop(self)


class _Selector(selectors.DefaultSelector):
    """Where an event loop waits for its next timer. This one moves the clock to it."""

    def __init__(self, clock: Clock) -> None:
        super().__init__()
        self._clock = clock
        self.threads = 0
        """Pieces of work that other threads do now."""

    def select(self, timeout: float | None = None) -> list[tuple[SelectorKey, int]]:
        if timeout is None or (timeout > 0 and self.threads):
            return super().select()  # only another thread can wake the loop
        ready = super().select(0)
        if not ready:
            self._clock.sleep(max(timeout, 0))
        return ready


class _Loop(asyncio.SelectorEventLoop):
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        self._waiting = _Selector(clock)
        super().__init__(self._waiting)
        # Timers this close together end at once. asyncio takes it from the real clock, and on
        # Windows with Python 3.11 that is 16 ms, longer than most waits in the tests.
        self._clock_resolution = 1e-9

    def time(self) -> float:
        return self._clock.now

    def run_in_executor(
        self, executor: Executor | None, func: Callable[..., Any], *args: Any
    ) -> asyncio.Future[Any]:
        future = super().run_in_executor(executor, func, *args)
        self._waiting.threads += 1
        future.add_done_callback(self._thread_is_done)
        return future

    def _thread_is_done(self, _: asyncio.Future[Any]) -> None:
        self._waiting.threads -= 1

    async def shutdown_default_executor(self, timeout: float | None = None) -> None:
        # Its threads end in real time, so a timeout on this clock would pass at once.
        await super().shutdown_default_executor()
