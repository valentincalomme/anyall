"""Settings and fixtures for all tests."""

import asyncio
import os
import sys
import time

import pytest
from hypothesis import settings

# This loads every module that measures time, so that the fixture finds them.
# ruff: ignore[unused-import]
import anyall.aio
from tests.clock import Clock

# A slow computer is not a bug, so no example has a time limit. In CI the examples are the
# same every time, so that a pull request only fails because of its own changes.
# `just explore` looks further, with new examples each time.
settings.register_profile("default", deadline=None)
settings.register_profile("ci", deadline=None, derandomize=True)
settings.register_profile("explore", deadline=None, max_examples=5000)
settings.load_profile("ci" if "CI" in os.environ else "default")


@pytest.fixture(autouse=True)
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Every test runs on a fake clock, so a busy machine cannot change the outcome.

    `time.sleep` and `asyncio.sleep` move it forward at once. In a test module, call them
    through `time` and `asyncio`: a `sleep` imported at the top would be the real one.
    """
    clock = Clock()
    real = (time.perf_counter, time.monotonic)
    for name, module in list(sys.modules.items()):
        if name.startswith("anyall."):
            for attribute, value in list(vars(module).items()):
                if any(value is function for function in real):
                    monkeypatch.setattr(module, attribute, clock.read)
    monkeypatch.setattr(time, "sleep", clock.sleep)
    # asyncio.run looks it up in asyncio.events.
    monkeypatch.setattr(asyncio.events, "new_event_loop", clock.loop)
    monkeypatch.setattr(asyncio, "new_event_loop", clock.loop)
    return clock
