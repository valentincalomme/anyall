"""Time that only moves when a test says so."""

from __future__ import annotations

import asyncio
import selectors
from selectors import SelectorKey


class Clock:
    """Stands in for `perf_counter`, `monotonic` and `sleep`. Code itself takes no time."""

    def __init__(self) -> None:
        self.now = 0.0

    def read(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def loop(self) -> asyncio.AbstractEventLoop:
        """An event loop in which `asyncio.sleep` and timeouts move this clock instead of waiting.

        Work in other threads takes no time on this clock, so don't race it against a timeout.
        """
        return _Loop(self)


class _Selector(selectors.DefaultSelector):
    """Where an event loop waits for its next timer. This one moves the clock to it."""

    def __init__(self, clock: Clock) -> None:
        super().__init__()
        self._clock = clock

    def select(self, timeout: float | None = None) -> list[tuple[SelectorKey, int]]:
        if timeout is None:
            return super().select()  # no timers, so only another thread can wake the loop
        ready = super().select(0)
        if not ready:
            self._clock.sleep(max(timeout, 0))
        return ready


class _Loop(asyncio.SelectorEventLoop):
    def __init__(self, clock: Clock) -> None:
        self._clock = clock
        super().__init__(_Selector(clock))

    def time(self) -> float:
        return self._clock.now

    async def shutdown_default_executor(self, timeout: float | None = None) -> None:
        # Its threads end in real time, so a timeout on this clock would pass at once.
        await super().shutdown_default_executor()
