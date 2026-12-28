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

## `check`

`@check` or `@check(after=other, cost=0.0)`

Adds details to a check. The function itself is returned unchanged. `after` takes one check or several that must have passed before this one may run. `cost` is what one call costs, for plans that minimise cost. Functions that need neither work without the decorator.

## `any_of`

`any_of(*checks, name=None)`

One check that passes if any part passes. Use it inside `checks` or `all_of`.

## `all_of`

`all_of(*checks, name=None)`

One check that passes if every part passes. Use it inside `checks` or `any_of`.

## `Group`

What `any_of` and `all_of` return. Call it with an input to get `True` or `False`. `checks` holds its parts in order.

## `profile`

`profile(decide, checks, samples)`

`decide` is `all` or `any`, whichever you use with these checks. Runs every check on every input and returns a `Profile`. A check is skipped on inputs where a check it relies on did not pass.

## `Profile`

Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `best` | the same checks as `Checks` in the suggested order |
| `current_seconds` | predicted mean time per input in the current order |
| `best_seconds` | predicted mean time per input in the suggested order |
| `saving` | share of the current time that the suggested order avoids, from 0 to 1 |
| `relations` | a `Relation` for each pair of checks whose results depend on each other |
| `stats` | a `CheckStats` for each check, in the current order |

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

## `Relation`

How the result of one check changes what to expect of another.

| Attribute | Meaning |
| --- | --- |
| `check` | the check it is about |
| `given` | the check whose result is known |
| `given_passed` | whether that check passed |
| `fail_rate` | share of those inputs that fail `check` |
| `usual_fail_rate` | share of all inputs that fail `check` |
| `inputs` | number of inputs with that result for `given` |

## `plan`

`plan(decide, checks, samples, split_by=None, minimise="time", max_splits=2, min_samples=30, min_gain=0.05)`

Runs every check on every input and returns a `Plan`.

| Argument | Meaning |
| --- | --- |
| `split_by` | properties the plan may use, such as `{"length": len}` |
| `minimise` | `"time"` or `"cost"` |
| `max_splits` | most property questions on one path |
| `min_samples` | fewest samples on each side of a property question |
| `min_gain` | how much better a more complex plan has to be, from 0 to 1 |

## `Plan`

Use it like `Checks`. Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `source` | the plan as a Python generator |
| `saving` | share of the current time or cost that it is expected to avoid |
| `current` | the `Usage` of the written order |
| `expected` | the `Usage` of the plan, on the same inputs |
| `samples` | number of inputs that `current` and `expected` are based on |

## `Usage`

Means per input: `seconds`, `cost`, and `runs` with the number of runs of each check.

## `compare`

`compare(decide, current, other, samples)`

Times two `Checks` or plans as they run in production and returns a `Comparison`. Each input goes to one of the two in turn, so it needs at least two inputs.

## `Comparison`

`current_seconds` and `other_seconds` are the measured mean times per input. `saving` is the share of the current time that the other version avoids, and is negative if it is slower.
