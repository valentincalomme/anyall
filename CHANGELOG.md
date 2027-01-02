# Changelog

What changed in each release, for people who use the package. What you can rely on between releases, and what "experimental" means, is in [Stable and experimental](https://valentincalomme.github.io/anyall/stability/). The changes for the next release are in [changes](https://github.com/valentincalomme/anyall/tree/main/changes).

<!-- towncrier release notes start -->

## 0.1.1 (2027-01-02)

### Changed

- Explain every argument and attribute in the docstrings, so that your editor can show them. `help()` shows the arguments too. ([#25](https://github.com/valentincalomme/anyall/pull/25))


## 0.1.0 (2027-01-01)

The first release with a stable part: code that uses it keeps working. [Stable and experimental](https://valentincalomme.github.io/anyall/stability/) lists what is in it. The changes below are since 0.1.0rc0.

### Added

- Add `python -m anyall skill`, which writes instructions for coding agents to a project. ([#22](https://github.com/valentincalomme/anyall/pull/22))
- Add a warning to `profile` when another order saves less than `checks` itself adds. ([#18](https://github.com/valentincalomme/anyall/pull/18))

### Changed

- Rename `rate` to `fails` in `Relation` and its JSON, because `rate` of a single check means something else. ([#22](https://github.com/valentincalomme/anyall/pull/22))
- Show a `lambda` with its file and line, so that several of them can be told apart. ([#18](https://github.com/valentincalomme/anyall/pull/18))

### Fixed

- Fix `explain()` changing what `all` or `any` gives afterwards. If a check raises an error before the answer is known, that error is raised, also when a later check would have settled it. ([#18](https://github.com/valentincalomme/anyall/pull/18))
- Fix async checks that `checks` could not recognise, such as a `lambda` that returns a coroutine. They counted as a pass, and now raise a `TypeError`. ([#18](https://github.com/valentincalomme/anyall/pull/18))
- Fix a check that raised an error running again on the same results. Its error is raised again instead. ([#18](https://github.com/valentincalomme/anyall/pull/18))
- Fix pytest showing an explanation twice in a failed test, by giving results a short `repr`. ([#18](https://github.com/valentincalomme/anyall/pull/18))

### Experimental

- Mark all async checks as experimental, because `some` and `every` do not take them yet. ([#22](https://github.com/valentincalomme/anyall/pull/22))
- Ignore slow calls inside a nested function when `find` guesses whether a check is slow. ([#21](https://github.com/valentincalomme/anyall/pull/21))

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
