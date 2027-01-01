# Design decisions

These are the choices that shape anyall, with their reasons and their price. If you disagree with one, open an issue and say what has changed since. Each has a status:

- **Decided** by the maintainer. Changing it needs their agreement first.
- **Working choice**, made while building. A better idea is welcome.

## What anyall is

### A hobby project with modest claims

*Decided.* It was built to see if it could be built. The order of checks is far down the list of things to optimise, and most code doesn't need this package. The documentation says so first, and shows measurements without any gain next to those with one. The price is that it doesn't sell itself.

### It suggests, and you decide

*Working choice.* `profile` and `plan` print a line or a function to copy into your code, where a colleague can review it. Nothing changes your source code. The price is a manual step after each measurement.

### Self-tuning is something you ask for

*Decided* that checks can tune themselves, because their speed changes over time: a table grows, gets an index, or a regex is replaced. It is separate from `checks`, which always keeps the order you wrote, because exploring makes some inputs slower.

## Using it from Python

### The builtins give the answer

*Decided.* You pass the results to `all` or `any`, as in `all(valid(user))`, and there is no function of our own such as `is_valid`. It reads like the code you already have. The price is that the builtins can be forgotten, so `if valid(user):` is an error.

### An explanation only runs what is still missing

*Decided.* `explain()` keeps the results that `all` already found, and runs only the other checks. So asking why something failed never costs more than running every check once.

### Looking at the results never changes the answer

*Working choice.* `all` and `any` give the same answer whether or not you called `explain()` first. A check that raised an error doesn't run again on the same results, because a second try could give another answer. The price is that you call `valid(user)` again if you do want to retry.

### Names are short

*Decided.* Modules and functions have short names, without underscores where possible: `some`, `every`, `tune`. The price is that a few, such as `checks`, are also names that people like for their own variables.

### Async checks have a module of their own

*Working choice.* Python's `all` and `any` can't wait, so async checks need `aio.all` and `aio.any`. In a module of their own they don't hide the builtins. The price is that some functions exist twice.

*Decided* that the whole module is experimental in 0.1.0. `some` and `every` don't take async checks yet, and nobody has used the module in real code. A promise is easy to add later, and hard to take back.

### A check says itself what it relies on

*Working choice.* `after` belongs to the check and not to the group, so every order that anyall looks at respects it. Without it, anyall assumes that a check works on any input, because it can't see that by itself.

### A check takes one input

*Working choice.* Conditions in real code often use several values, and those have to be put together in [one object](../guides/patterns.md#use-several-inputs) first. That is the price. Support for several arguments can be added later without breaking anything, and it can't be taken away again.

### Results are data first

*Decided.* Every result has typed attributes and exports to JSON, and the printed version comes on top. It is a *working choice* that this data never holds an input, and that it gives errors by type only, because a log is a bad place for personal data.

## How it chooses

### Predictions come from recorded results

*Working choice.* Sorting checks by time and failure rate assumes that they are independent. Real checks often reject the same inputs, so anyall replays what it recorded for each input. [How it works](../guides/how-it-works.md) explains this. The price is that profiling runs every check on every sample.

### A plan is judged on other inputs than it was made from

*Working choice.* Many properties of an input seem useful by chance. Half of the samples make the plan, and it has to be at least 5% better on the other half. The price is that it needs twice as many samples.

### Async checks get a trial

*Working choice.* A busy service makes every check slow, so the prediction for another way is wrong exactly when it matters. `aio.plan` and `aio.tune` therefore time the best options for real. The price is that a trial can be slower than what you had.

### Measurements are in one file

*Working choice*, the same as in slimify. The scripts in `benchmarks` write their numbers to one file, and the pages read it, with the percentages worked out. The same number was on up to three pages before. The price is that the text of those pages is harder to read on GitHub, which shows the code instead of the numbers.

## What you can rely on

### Unsettled parts are experimental, and stay

*Decided.* A part that isn't settled is marked as experimental instead of being removed. [Stable and experimental](../stability.md) has the list and the promise.

It is a *working choice* that using such a part gives no warning when your code runs. The documentation, the docstring and the changelog say it. The price is that someone who reads none of them can be surprised.

*Decided* that `plan` keeps splitting on properties of the input, as an experimental part. It only helped in simulations so far. The price is code and explanation for something without a known use.

### Instructions for agents come with the package

*Decided* that coding agents should get instructions with the package. How is a *working choice*, copied from slimify: a file in the package, so that it describes the version that someone has, and `python -m anyall skill` to copy it to a project. The price is a text that repeats part of the documentation, so `tests/usage/test_agents.py` runs what it shows.

### No dependencies

*Working choice.* A package that you try out of curiosity should be easy to remove again, and checks run in the middle of other people's code. The price is that searching for the best order is done in plain Python, so it only covers every order up to 14 checks.

## How it is built

### The documentation describes the last release

*Working choice*, the same as in slimify. People then don't read about features that they can't install yet. The last release has the main address, and `main` is next to it in [`dev`](index.md#what-gets-published). The price is that a correction in the text waits for the next release, and that there is no menu to choose a version.

### Tests run on a clock of their own

*Working choice.* In tests, `sleep` moves a fake clock forward instead of waiting. A busy machine then can't change the outcome, and the tests take seconds. The price is that they say nothing about real speed. The scripts in `benchmarks` measure that, and are run by hand.

### The Python reference is made from the docstrings

*Working choice*, the same as in slimify. A name, argument or attribute is then explained once, where it is written, and editors and `help()` show the same text. [mkdocstrings](https://mkdocstrings.github.io) makes the page. Its groups and their order are still written by hand, so that what belongs together stays together. The price is that a docstring can't link to a guide, and about ten more packages for those who build the documentation.
