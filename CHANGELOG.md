# Changelog

What changed in each release, for people who use the package. What you can rely on between releases, and what "experimental" means, is in [Stable and experimental](https://github.com/valentincalomme/anyall/blob/main/docs/stability.md). The changes for the next release are in [changes](https://github.com/valentincalomme/anyall/tree/main/changes).

<!-- towncrier release notes start -->

## 0.1.0rc0 (2026-12-28)

The first release, to try out.

### Added

- `checks` puts functions together that each check one thing, and gives results that you pass to `all` or `any`. `check`, `some` and `every` name and combine checks.
- `explain()` shows what every check returned, not only the first that failed.
- `profile` measures how long each check takes, how often it fails and how the checks relate, and suggests an order. `compare` measures two orders against each other.
- `aio.checks` does the same for async checks, and `aio.together` runs some of them at the same time. `aio.all` and `aio.any` give the answer, and `aio.compare` measures two orders.
- Every result can be printed, or exported with `.dict()` and `.json()`.

### Experimental

- `plan` chooses the next check from earlier results and properties of the input. `aio.plan` finds out which async checks to run together. `check(cost=...)` tells them what a check costs.
- `tune` keeps measuring while the code runs, and changes the order when another one is faster. `aio.tune` does this for async checks, and also changes which ones run together.
- `python -m anyall find` lists conditions in your code where the order may matter.
