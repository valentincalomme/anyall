"""The same for checks that wait: run them one by one, together, or in a mix.

Use it as `from anyall import aio`, because it has its own `all` and `any`.

Experimental: everything in this module can change in any release.
"""

from anyall._aio import Checks, Results, checks, together
from anyall._aioplan import Option, Plan, compare, plan
from anyall._aiotuning import TunedChecks, TuningInfo, tune

__all__ = [
    "Checks",
    "Option",
    "Plan",
    "Results",
    "TunedChecks",
    "TuningInfo",
    "all",
    "any",
    "checks",
    "compare",
    "plan",
    "together",
    "tune",
]


async def all(results: Results) -> bool:
    """Like the builtin: stop at the first check that fails, and cancel those still running.

    Experimental: this can change in any release.
    """
    return await results.decide(False)


async def any(results: Results) -> bool:
    """Like the builtin: stop at the first check that passes, and cancel those still running.

    Experimental: this can change in any release.
    """
    return await results.decide(True)
