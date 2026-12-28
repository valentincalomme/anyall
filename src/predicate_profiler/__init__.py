"""Combine checks, explain their results, and find the cheapest way to run them."""

from predicate_profiler._checks import Group, all_of, any_of, check
from predicate_profiler._explain import Explanation
from predicate_profiler._plan import Plan, Usage, plan
from predicate_profiler._profile import (
    CheckStats,
    Comparison,
    Profile,
    Relation,
    compare,
    profile,
)

__all__ = [
    "CheckStats",
    "Comparison",
    "Explanation",
    "Group",
    "Plan",
    "Profile",
    "Relation",
    "Usage",
    "all_of",
    "any_of",
    "check",
    "compare",
    "plan",
    "profile",
]
