"""Stand-ins that several test files use."""

from collections.abc import Mapping, Sequence

from anyall import check
from anyall._checks import Predicate


def make_checks(count: int, needs: Mapping[int, Sequence[int]] | None = None) -> list[Predicate]:
    """Checks named c0, c1, ... Only their identity matters: results are fed in."""
    checks: list[Predicate] = []
    for i in range(count):

        def f(x: object) -> bool:
            return True

        f.__name__ = f"c{i}"
        checks.append(check(after=[checks[j] for j in (needs or {}).get(i, ())])(f))
    return checks
