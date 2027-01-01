"""The same for checks that wait: run them one by one, together, or in a mix.

Use it as `from anyall import aio`. Its own `all` and `any` would hide the builtins if you
import them by name.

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

    If a check raises an error, it is raised, unless another check already settled the answer.

    Args:
        results: What calling `aio.Checks` or `aio.TunedChecks` with an input returns.
    """
    return await results.decide(False)


async def any(results: Results) -> bool:
    """Like the builtin: stop at the first check that passes, and cancel those still running.

    Experimental: this can change in any release.

    If a check raises an error, it is raised, unless another check already settled the answer.

    Args:
        results: What calling `aio.Checks` or `aio.TunedChecks` with an input returns.
    """
    return await results.decide(True)
