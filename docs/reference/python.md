# Python reference

This page describes every public name in `anyall` and `anyall.aio`. The [commands](commands.md) have their own page. For an introduction, see the [tutorial](../start/tutorial.md).

These words have the same meaning everywhere:

- A **check** is a function that takes one input. Its result counts as passed if it is true in Python. It must not change anything.
- **`decide`** is the builtin `all` or `any`, whichever you pass the results to.
- **`samples`** is a list, or another iterable, of inputs that look like those in production.
- **Times** are in seconds. **Shares**, such as `saving` and `gain`, are from 0 to 1.

Names marked *Experimental* can change in any release, and the others keep working. [Stable and experimental](../stability.md) explains the difference. Attributes that are not on this page are internal and can change without notice.

## Define checks

### `checks`

`checks(*parts, name=None)`

Puts checks together, in the order to run them.

| Argument | Meaning |
| --- | --- |
| `parts` | functions, or groups made with `some` or `every` |
| `name` | shown in reports, `"checks"` by default |

Returns [`Checks`](#checks_1). Raises `ValueError` if a check appears twice or comes before one it relies on, and `TypeError` if a check is async.

### `Checks`

Call it with an input to get [`Results`](#results). Calling it does not run anything yet. It does not depend on the input, so define it once and use it everywhere, also from several threads.

| Attribute | Meaning |
| --- | --- |
| `parts` | the checks, in order |

### `Results`

The results for one input. This is an iterable with `True` or `False` for each check, to pass to `all` or `any`.

- A check runs when its result is asked for, and never twice.
- If a check raises an error, iterating raises it too.
- `bool(results)` raises `TypeError`, so that a forgotten `all` does not go unnoticed.
- Printing shows what ran so far, without running anything.

| Method | Meaning |
| --- | --- |
| `explain()` | runs the checks that have no result yet, and returns an [`Explanation`](#explanation) |

### `Explanation`

What each check returned for one input. Print it to see everything.

| Attribute | Meaning |
| --- | --- |
| `failed` | names of the single checks that failed or raised an error |
| `parts` | an `Explanation` for each check, and for each part of a group |
| `name` | name of the check |
| `passed` | `True`, `False`, or `None` if it was skipped or raised an error |
| `error` | the error it raised, or `None` |
| `status` | `"passed"`, `"failed"`, `"error"` or `"skipped"` |

A check is skipped if a check that it relies on did not pass. On the outer explanation, `passed` is always `None`, because it does not know if you use `all` or `any`.

| Method | Meaning |
| --- | --- |
| `dict(messages=False)` | [plain data](../guides/data.md), with the text of errors if `messages` is true |
| `json(indent=None, messages=False)` | the same as JSON |

### `check`

`@check` or `@check(after=(), cost=0.0)`

Adds details to a function. The function itself does not change. Checks that need neither work without the decorator.

| Argument | Meaning |
| --- | --- |
| `after` | one check, or several, that must have passed before this one may run |
| `cost` | what one call costs, in any unit, for plans that minimise cost. *[Experimental](../stability.md)* |

### `some`

`some(*checks, name=None)`

One check that passes if any part passes. Use it inside `checks` or `every`. Returns a [`Group`](#group).

### `every`

`every(*checks, name=None)`

One check that passes if every part passes. Use it inside `checks` or `some`. Returns a [`Group`](#group).

### `Group`

Call it with an input to get `True` or `False`. It stops as soon as the answer is known.

| Attribute | Meaning |
| --- | --- |
| `checks` | its parts, in order |
| `kind` | `"some"` or `"every"` |

## Measure

### `profile`

`profile(decide, checks, samples)`

Runs every check on every input and finds the fastest order. A check is skipped on inputs where a check that it relies on settled the answer. An error in a check is counted and not raised. The suggested order never raises an error on a sample where the written one does not.

Returns a [`Profile`](#profile_1).

### `Profile`

Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `best` | the same checks as `Checks`, in the suggested order |
| `before` | predicted mean time per input in the written order |
| `after` | predicted mean time per input in the suggested order |
| `saving` | share of the time that the suggested order avoids |
| `stats` | a [`CheckStats`](#checkstats) for each check, in the written order |
| `relations` | a [`Relation`](#relation) for each pair of checks whose results depend on each other |
| `outcomes` | an [`Outcome`](#outcome) for every combination of results that was seen |
| `order` | the suggested order as positions in the written one |

| Method | Meaning |
| --- | --- |
| `dict()`, `json(indent=None)` | the profile as [data](../guides/data.md) |

### `CheckStats`

What was measured for one check. A check settles the answer if it fails with `all`, or passes with `any`.

| Attribute | Meaning |
| --- | --- |
| `name` | name of the check |
| `runs` | number of inputs it ran on |
| `seconds` | total time |
| `decided` | number of inputs where it settled the answer |
| `raised` | number of inputs where it raised an error |
| `mean` | mean time per run |
| `rate` | share of runs that settled the answer |
| `rank` | time per settled answer, lower is better. Infinite if it never settled one |

### `Relation`

How the result of one check changes what to expect of another.

| Attribute | Meaning |
| --- | --- |
| `check` | the check it is about |
| `given` | the check whose result is known |
| `passed` | whether that check passed |
| `fails` | share of those inputs that fail `check` |
| `usual` | share of all inputs that fail `check` |
| `inputs` | number of inputs with that result for `given` |

### `Outcome`

Sample inputs on which every check did the same. The lists follow the written order.

| Attribute | Meaning |
| --- | --- |
| `results` | what each check did: `"passed"`, `"failed"`, `"error"` or `"skipped"` |
| `inputs` | number of inputs |
| `seconds` | total time of each check on these inputs |

### `compare`

`compare(decide, current, other, samples)`

Times two versions as they run in production. Each input goes to one of the two in turn. `current` and `other` can be `Checks`, a `Plan` or `TunedChecks`.

Returns a [`Comparison`](#comparison). Raises `ValueError` with fewer than two inputs. Errors in checks are raised.

### `Comparison`

| Attribute | Meaning |
| --- | --- |
| `before` | measured mean time per input of `current` |
| `after` | measured mean time per input of `other` |
| `saving` | share of the time that `other` avoids, negative if it is slower |

| Method | Meaning |
| --- | --- |
| `dict()`, `json(indent=None)` | the comparison as [data](../guides/data.md) |

## Plan

### `plan`

*[Experimental](../stability.md).*

`plan(decide, checks, samples, split=None, minimise="time", splits=2, smallest=30, gain=0.05)`

Finds which check to run next, given the results so far. Runs every check on every sample. Half of the samples make the plan, and the other half judge it.

| Argument | Meaning |
| --- | --- |
| `split` | properties the plan may use, such as `{"length": len}` |
| `minimise` | `"time"` or `"cost"` |
| `splits` | most property questions on one path |
| `smallest` | fewest samples on each side of a property question |
| `gain` | how much better a more complex plan has to be |

Returns a [`Plan`](#plan_2). Raises `ValueError` with fewer than two samples, or if there are too many combinations to search.

### `Plan`

*[Experimental](../stability.md).*

Call it with an input to get [`Results`](#results), like `Checks`. Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `source` | the plan as a Python generator, to paste into your code |
| `saving` | share of the time or cost that it is expected to avoid |
| `before` | the [`Usage`](#usage) of the written order |
| `after` | the [`Usage`](#usage) of the plan, on the same inputs |
| `samples` | number of inputs that `before` and `after` are based on |
| `minimise` | `"time"` or `"cost"` |

| Method | Meaning |
| --- | --- |
| `dict()`, `json(indent=None)` | the plan as [data](../guides/data.md), with its steps |

### `Usage`

*[Experimental](../stability.md).*

Means per input.

| Attribute | Meaning |
| --- | --- |
| `seconds` | time |
| `cost` | cost, in the unit you gave to `check` |
| `runs` | how often each check ran, in the written order |

## Self-tune

### `tune`

*[Experimental](../stability.md).*

`tune(decide, checks, explore=0.02, window=200, ttl=None, gain=0.05, minimise="time")`

Lets checks measure themselves in use and change their own order. See [Self-tuning](../guides/self-tuning.md) for what that costs.

| Argument | Meaning |
| --- | --- |
| `explore` | what exploring may add, as a share of the usual time or cost. 0 turns it off |
| `window` | how many explored inputs to remember, at least 50 |
| `ttl` | forget explored inputs after this many seconds |
| `gain` | how much better a new order has to be |
| `minimise` | `"time"` or `"cost"` |

Returns [`TunedChecks`](#tunedchecks). Raises `ValueError` if an argument is out of range, or if you minimise cost and no check has one.

### `TunedChecks`

*[Experimental](../stability.md).*

Call it with an input to get [`Results`](#results), like `Checks`. Create it once and keep it, because it holds the statistics. It can be used from several threads.

| Method | Meaning |
| --- | --- |
| `info()` | what it did so far, as a [`TuningInfo`](#tuninginfo) |
| `reset()` | forgets everything and goes back to the written order |

### `TuningInfo`

*[Experimental](../stability.md).*

Print it for a summary.

| Attribute | Meaning |
| --- | --- |
| `inputs` | inputs seen |
| `explored` | how many of them were explored |
| `changes` | how often the order changed |
| `rate` | share of inputs that is explored now |
| `extra` | what exploring adds, as a share of the usual time or cost |
| `profile` | the statistics kept now, as a [`Profile`](#profile_1) whose `best` is the order in use |
| `before` | the [`Usage`](#usage) of the written order |
| `after` | the [`Usage`](#usage) of the order in use |
| `minimise` | `"time"` or `"cost"` |

| Method | Meaning |
| --- | --- |
| `dict()`, `json(indent=None)` | the summary as [data](../guides/data.md) |

## Async checks

### `aio`

*[Experimental](../stability.md).*

The module for async checks: `from anyall import aio`. Do not import its `all` and `any` by name, because they would hide the builtins. See [Fan out or wait](../guides/async.md).

### `aio.checks`

*[Experimental](../stability.md).*

`aio.checks(*parts, name=None)`

Like [`checks`](#checks), for checks of which some are async. `parts` are functions or `aio.together(...)`. Returns [`aio.Checks`](#aiochecks_1).

### `aio.together`

*[Experimental](../stability.md).*

`aio.together(*checks)`

Runs these checks at the same time, inside `aio.checks`.

### `aio.Checks`

*[Experimental](../stability.md).*

Call it with an input to get [`aio.Results`](#aioresults).

| Attribute | Meaning |
| --- | --- |
| `stages` | the checks as groups that run after each other |
| `checks` | all checks, in order |

### `aio.Results`

*[Experimental](../stability.md).*

The results for one input, to pass to `aio.all` or `aio.any`. A check that finished never runs again.

| Method | Meaning |
| --- | --- |
| `await explain()` | runs the checks that have no result yet, and returns an [`Explanation`](#explanation) |

### `aio.all`

*[Experimental](../stability.md).*

`await aio.all(results)`

Like `all`. Stops at the first check that fails and cancels those still running. If a check raises an error, it is raised, unless another check already settled the answer.

### `aio.any`

*[Experimental](../stability.md).*

`await aio.any(results)`

Like `any`. Stops at the first check that passes and cancels those still running.

### `aio.plan`

*[Experimental](../stability.md).*

`await aio.plan(decide, checks, samples, calls=None, cost=None, parallel=None, clients=1, trials=5, gain=0.05)`

Finds the fastest way to run the checks within the limits. `decide` is the builtin `all` or `any`.

| Argument | Meaning |
| --- | --- |
| `calls` | most calls per input, on average |
| `cost` | highest cost per input, on average |
| `parallel` | most checks at the same time |
| `clients` | how many inputs to handle at once while timing |
| `trials` | how many options to run for real, or 0 to trust the prediction |
| `gain` | how much faster a new way has to be |

Returns an [`aio.Plan`](#aioplan_1). Raises `ValueError` with fewer than two samples, with more than seven checks, or if nothing fits the limits.

### `aio.Plan`

*[Experimental](../stability.md).*

Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `best` | the same checks as `aio.Checks`, run in the suggested way |
| `saving` | share of the time that it avoids |
| `decide` | `"all"` or `"any"` |
| `before` | the [`aio.Option`](#aiooption) for the way you wrote them |
| `after` | the [`aio.Option`](#aiooption) for `best` |
| `options` | the options that were considered, from the fewest calls to the fastest prediction |
| `samples` | number of inputs that the figures are based on |

| Method | Meaning |
| --- | --- |
| `dict()`, `json(indent=None)` | the plan as [data](../guides/data.md) |

### `aio.Option`

*[Experimental](../stability.md).*

One way to run the checks, with means per input.

| Attribute | Meaning |
| --- | --- |
| `checks` | the checks as `aio.Checks`, run this way |
| `calls` | number of calls |
| `cost` | cost, in the unit you gave to `check` |
| `predicted` | predicted time |
| `measured` | measured time, or `None` if it was not run for real |
| `seconds` | the measured time, or else the predicted one |

### `aio.tune`

*[Experimental](../stability.md).*

`aio.tune(decide, checks, calls=None, parallel=None, explore=0.02, window=200, ttl=None, gain=0.05, minimise="time")`

Lets async checks measure themselves in use, and change their order and which ones run together. See [Self-tuning](../guides/self-tuning.md#async-checks) for how it decides and what it costs. `decide` is the builtin `all` or `any`.

| Argument | Meaning |
| --- | --- |
| `calls` | most calls per input, on average |
| `parallel` | most checks at the same time, by default the size of the largest group you wrote |
| `explore` | what exploring may add, as a share of the usual time or cost. Lost trials may add as much again. 0 turns both off |
| `window` | how many explored inputs to remember, at least 50 |
| `ttl` | forget explored inputs after this many seconds |
| `gain` | how much faster or cheaper a new way has to be |
| `minimise` | `"time"` or `"cost"` |

Returns [`aio.TunedChecks`](#aiotunedchecks). Raises `ValueError` if an argument is out of range, with more than seven checks, or if you minimise cost and no check has one.

### `aio.TunedChecks`

*[Experimental](../stability.md).*

Call it with an input to get [`aio.Results`](#aioresults), like `aio.Checks`. Create it once and keep it, because it holds the statistics. Use it from one event loop.

| Method | Meaning |
| --- | --- |
| `info()` | what it did so far, as an [`aio.TuningInfo`](#aiotuninginfo) |
| `reset()` | forgets everything and goes back to the way you wrote the checks |

### `aio.TuningInfo`

*[Experimental](../stability.md).*

Print it for a summary.

| Attribute | Meaning |
| --- | --- |
| `best` | the way in use, as `aio.Checks` |
| `inputs` | inputs seen |
| `explored` | how many of them were explored |
| `changes` | how often it started to use another way |
| `rate` | share of inputs that is explored now |
| `extra` | what exploring adds, as a share of the usual time or cost |
| `samples` | explored inputs that are kept now |
| `before` | the [`aio.Option`](#aiooption) for the way you wrote the checks |
| `after` | the [`aio.Option`](#aiooption) for the way in use, with the time measured on recent inputs |
| `trying` | the way that is on trial, or `None` |
| `decide` | `"all"` or `"any"` |
| `minimise` | `"time"` or `"cost"` |

| Method | Meaning |
| --- | --- |
| `dict()`, `json(indent=None)` | the summary as [data](../guides/data.md) |

### `aio.compare`

*[Experimental](../stability.md).*

`await aio.compare(decide, current, other, samples, clients=1)`

Times two `aio.Checks` or `aio.TunedChecks`, with `clients` inputs at a time. Returns a [`Comparison`](#comparison). Raises `ValueError` with fewer than two inputs. A check that raises an error is timed like any other.

## Logging

Self-tuning logs every change to the `anyall` logger, at level `INFO`.
