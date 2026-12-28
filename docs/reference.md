# Reference

## `checks`

`checks(*parts, name=None)`

Defines checks once, in the order to run them, and returns `Checks`. `name` is shown in reports.

## `Checks`

Call it with an input to get `Results`. `parts` holds the checks in order.

## `Results`

An iterable with `True` or `False` for each check. Pass it to `all` or `any`. A check runs when its result is asked for, and never twice. A check that raises an error raises it here too. Printing the results shows what ran so far, without running anything.

`explain()` runs the checks that are left and returns an `Explanation`.

## `Explanation`

What each check returned. Print it to see everything.

| Attribute | Meaning |
| --- | --- |
| `failed` | names of the checks that failed or raised an error |
| `parts` | an `Explanation` for each check, and for each part of a nested check |
| `name` | name of the check |
| `passed` | `True`, `False`, or `None` if it did not run or raised an error |
| `error` | the error it raised, if any |
| `status` | `"passed"`, `"failed"`, `"error"` or `"skipped"` |

`dict(messages=False)` and `json(indent=None, messages=False)` return it [as data](data.md). `Profile`, `Plan`, `aio.Plan`, `Comparison` and `TuningInfo` have `dict()` and `json(indent=None)` too.

## `check`

`@check` or `@check(after=other, cost=0.0)`

Adds details to a check. The function itself is returned unchanged. `after` takes one check or several that must have passed before this one may run. `cost` is what one call costs, for plans that minimise cost. Functions that need neither work without the decorator.

## `some`

`some(*checks, name=None)`

One check that passes if any part passes. Use it inside `checks` or `every`.

## `every`

`every(*checks, name=None)`

One check that passes if every part passes. Use it inside `checks` or `some`.

## `Group`

What `some` and `every` return. Call it with an input to get `True` or `False`. `checks` holds its parts in order.

## `profile`

`profile(decide, checks, samples)`

`decide` is `all` or `any`, whichever you use with these checks. Runs every check on every input and returns a `Profile`. A check is skipped on inputs where a check it relies on did not pass.

## `Profile`

Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `best` | the same checks as `Checks` in the suggested order |
| `before` | predicted mean time per input in the current order, in seconds |
| `after` | predicted mean time per input in the suggested order, in seconds |
| `saving` | share of the current time that the suggested order avoids, from 0 to 1 |
| `relations` | a `Relation` for each pair of checks whose results depend on each other |
| `stats` | a `CheckStats` for each check, in the current order |
| `outcomes` | an `Outcome` for every combination of results that was seen |

## `CheckStats`

| Attribute | Meaning |
| --- | --- |
| `name` | name of the check |
| `runs` | number of inputs it ran on |
| `seconds` | total time |
| `decided` | number of inputs where it settled the answer |
| `raised` | number of inputs where it raised an error |
| `mean` | mean time per run |
| `rate` | share of runs that settled the answer |
| `rank` | time per settled answer, lower is better |

## `Outcome`

Sample inputs on which every check did the same. The lists follow the current order of the checks.

| Attribute | Meaning |
| --- | --- |
| `results` | what each check did: `"passed"`, `"failed"`, `"error"` or `"skipped"` |
| `inputs` | number of inputs |
| `seconds` | total time of each check on these inputs |

## `Relation`

How the result of one check changes what to expect of another.

| Attribute | Meaning |
| --- | --- |
| `check` | the check it is about |
| `given` | the check whose result is known |
| `passed` | whether that check passed |
| `rate` | share of those inputs that fail `check` |
| `usual` | share of all inputs that fail `check` |
| `inputs` | number of inputs with that result for `given` |

## `plan`

`plan(decide, checks, samples, split=None, minimise="time", splits=2, smallest=30, gain=0.05)`

Runs every check on every input and returns a `Plan`.

| Argument | Meaning |
| --- | --- |
| `split` | properties the plan may use, such as `{"length": len}` |
| `minimise` | `"time"` or `"cost"` |
| `splits` | most property questions on one path |
| `smallest` | fewest samples on each side of a property question |
| `gain` | how much better a more complex plan has to be, from 0 to 1 |

## `Plan`

Use it like `Checks`. Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `source` | the plan as a Python generator |
| `saving` | share of the current time or cost that it is expected to avoid |
| `before` | the `Usage` of the written order |
| `after` | the `Usage` of the plan, on the same inputs |
| `samples` | number of inputs that `before` and `after` are based on |

## `Usage`

Means per input: `seconds`, `cost`, and `runs` with the number of runs of each check.

## `aio`

The module for async checks: `from anyall import aio`. It has its own `checks`, `plan`, `compare`, `all` and `any`.

## `aio.checks`

`aio.checks(*parts, name=None)`

Like `checks`, for checks of which some are async. Returns `aio.Checks`.

## `aio.together`

`aio.together(*checks)`

Runs these checks at the same time, inside `aio.checks`.

## `aio.Checks`

Call it with an input to get `aio.Results`. `stages` holds the checks as groups that run after each other, and `checks` holds them all in order.

## `aio.Results`

The results for one input. Pass it to `aio.all` or `aio.any`. `await results.explain()` runs the checks that have no result yet and returns an `Explanation`.

## `aio.all`

`await aio.all(results)`

Like `all`. Stops at the first check that fails and cancels those still running.

## `aio.any`

`await aio.any(results)`

Like `any`. Stops at the first check that passes and cancels those still running.

## `aio.plan`

`await aio.plan(decide, checks, samples, calls=None, cost=None, parallel=None, clients=1, trials=5, gain=0.05)`

Finds the fastest way to run the checks within the limits, and returns an `aio.Plan`. `decide` is `all` or `any`.

| Argument | Meaning |
| --- | --- |
| `calls` | most calls per input, on average |
| `cost` | highest cost per input, on average |
| `parallel` | most checks at the same time |
| `clients` | how many inputs to handle at once while timing |
| `trials` | how many options to run for real, or 0 to trust the prediction |
| `gain` | how much faster a new way has to be, from 0 to 1 |

## `aio.Plan`

Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `best` | the same checks as `aio.Checks`, run in the suggested way |
| `saving` | share of the current time that it avoids |
| `decide` | `"all"` or `"any"` |
| `before` | the `Option` for the way you wrote them |
| `after` | the `Option` for `best` |
| `options` | every `Option` that was considered worthwhile, from the fewest calls to the fastest prediction |
| `samples` | number of inputs that the figures are based on |

## `aio.Option`

One way to run the checks, with means per input: `calls`, `cost`, `predicted` seconds, and `measured` seconds if it was run for real. `seconds` is the measured time, or else the predicted one. `checks` holds the `aio.Checks`.

## `aio.compare`

`await aio.compare(decide, current, other, samples, clients=1)`

Times two `aio.Checks`, with `clients` inputs at a time, and returns a `Comparison`.

## `tune`

`tune(decide, checks, explore=0.02, window=200, ttl=None, gain=0.05, minimise="time")`

Returns `TunedChecks`, which measure themselves in use and change their own order. `decide` is `all` or `any`.

| Argument | Meaning |
| --- | --- |
| `explore` | what exploring may add, as a share of the usual time or cost. 0 turns it off |
| `window` | how many explored inputs to remember, at least 50 |
| `ttl` | forget explored inputs after this many seconds |
| `gain` | how much faster or cheaper a new order has to be, from 0 to 1 |
| `minimise` | `"time"` or `"cost"` |

## `TunedChecks`

Call it with an input and pass the results to `all` or `any`, as with `Checks`. `info()` returns a `TuningInfo`, and `reset()` forgets everything and goes back to the written order.

## `TuningInfo`

Print it for a summary.

| Attribute | Meaning |
| --- | --- |
| `inputs`, `explored` | inputs seen, and how many of them were explored |
| `changes` | how often the order changed |
| `rate` | share of inputs that is explored now |
| `extra` | what exploring adds, as a share of the usual time or cost |
| `profile` | the statistics kept now, as a `Profile` whose `best` is the order in use |
| `before`, `after` | the `Usage` of the written order, and of the order in use |

## `compare`

`compare(decide, current, other, samples)`

Times two `Checks` or plans as they run in production and returns a `Comparison`. Each input goes to one of the two in turn, so it needs at least two inputs.

## `Comparison`

`before` and `after` are the measured mean times per input, in seconds. `saving` is the share of the current time that the other version avoids, and is negative if it is slower.
