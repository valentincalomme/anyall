# Changelog

What changed in each release, for people who use the package. What you can rely on between releases, and what "experimental" means, is in [Stable and experimental](https://github.com/valentincalomme/anyall/blob/main/docs/stability.md).

## Unreleased

The first release.

### Added

- `checks` turns a function that yields checks into something you can pass to `all` and `any`. `check`, `some` and `every` name and combine checks.
- `explain()` shows what every check returned, not only the first that failed.
- `profile` measures how long each check takes, how often it fails and how the checks relate, and suggests an order. `compare` measures two orders against each other.
- `aio.checks` does the same for async checks, and `aio.together` runs some of them at the same time. `aio.all` and `aio.any` give the answer, and `aio.compare` measures two orders.
- Every result can be printed, or exported with `.dict()` and `.json()`.

### Experimental

- `plan` and `aio.plan` choose the next check from earlier results and properties of the input. `check(cost=...)` tells them what a check costs.
- `tune` keeps measuring while the code runs, and changes the order when another one is faster.
- `python -m anyall find` lists conditions in your code where the order may matter.
