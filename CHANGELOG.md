# Changelog

What changed in each release, for people who use the package. What you can rely on between releases, and what "experimental" means, is in [Stable and experimental](https://github.com/valentincalomme/anyall/blob/main/docs/stability.md).

## Unreleased

The first release.

### Added

- `checks` puts functions together that each check one thing, and gives results that you pass to `all` or `any`. `check`, `some` and `every` name and combine checks.
- `explain()` shows what every check returned, not only the first that failed.
- `profile` measures how long each check takes, how often it fails and how the checks relate, and suggests an order. `compare` measures two orders against each other.
- `aio.checks` does the same for async checks, and `aio.together` runs some of them at the same time. `aio.all` and `aio.any` give the answer, and `aio.compare` measures two orders.
- Every result can be printed, or exported with `.dict()` and `.json()`.

### Fixed

These are changes since the trial version 0.1.0rc0.

- `explain()` no longer changes what `all` or `any` gives afterwards. If a check raises an error before the answer is known, that error is raised, also when a later check would have settled it.
- A check that raised an error does not run again on the same results. Its error is raised again.
- An async check that `checks` could not recognise, such as a `lambda` that returns a coroutine, raises a `TypeError`. It used to count as a pass.
- In a failed test, pytest shows an explanation once instead of twice, because results have a short `repr`.
- A `lambda` is shown with its file and line, so that several of them can be told apart.
- `profile` warns when another order saves less than `checks` itself adds.

### Experimental

- `plan` chooses the next check from earlier results and properties of the input. `aio.plan` finds out which async checks to run together. `check(cost=...)` tells them what a check costs.
- `tune` keeps measuring while the code runs, and changes the order when another one is faster. `aio.tune` does this for async checks, and also changes which ones run together.
- `python -m anyall find` lists conditions in your code where the order may matter.
