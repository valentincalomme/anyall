"""The same for checks that wait: run them one by one, together, or in a mix.

Use it as `from anyall import aio`, because it has its own `all` and `any`.
"""

from anyall._aio import Checks, Results, checks, together
from anyall._aioplan import Option, Plan, compare, plan

__all__ = [
    "Checks",
    "Option",
    "Plan",
    "Results",
    "all",
    "any",
    "checks",
    "compare",
    "plan",
    "together",
]


async def all(results: Results) -> bool:
    """Like the builtin: stop at the first check that fails, and cancel those still running."""
    return await results.decide(False)


async def any(results: Results) -> bool:
    """Like the builtin: stop at the first check that passes, and cancel those still running."""
    return await results.decide(True)
