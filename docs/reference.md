# Reference

## `check`

`@check` or `@check(after=other, cost=0.0)`

Marks a function as a check. The function itself is returned unchanged. `after` takes one check or several that must have run without settling the answer before this one may run. `cost` is what one call costs, for plans that minimise cost. Functions that need neither work without the decorator.

## `all_of`

`all_of(*checks, name=None)`

Returns a `Group` that is true if every check passes, and stops at the first that fails. `name` is shown in reports.

## `any_of`

`any_of(*checks, name=None)`

Returns a `Group` that is true if at least one check passes, and stops at the first that does.

## `Group`

Checks combined by `all_of` or `any_of`. Call it with an input to get `True` or `False`. `checks` holds the checks in order. `explain(item)` runs every check and returns an `Explanation`.

## `Explanation`

The result of a group for one input, with that of each part. It is true if the group passed. Print it to see everything.

| Attribute | Meaning |
| --- | --- |
| `name` | name of the check or group |
| `passed` | `True`, `False`, or `None` if it did not run or raised an error |
| `error` | the error it raised, if any |
| `parts` | an `Explanation` for each part of a group |
| `failed` | names of the checks that failed or raised an error |

## `profile`

`profile(group, samples)`

Runs every check on every input and returns a `Profile`. A check is skipped on inputs where a check it relies on settled the answer.

## `Profile`

Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `best` | the same checks as a `Group` in the suggested order |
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

`plan(group, samples, split_by=None, minimise="time", max_splits=2, min_samples=30, min_gain=0.05)`

Runs every check on every input and returns a `Plan`.

| Argument | Meaning |
| --- | --- |
| `split_by` | properties the plan may use, such as `{"length": len}` |
| `minimise` | `"time"` or `"cost"` |
| `max_splits` | most property questions on one path |
| `min_samples` | fewest samples on each side of a property question |
| `min_gain` | how much better a more complex plan has to be, from 0 to 1 |

## `Plan`

Call it like the group. Print it for the report.

| Attribute | Meaning |
| --- | --- |
| `source` | the plan as a Python function |
| `saving` | share of the current time or cost that it is expected to avoid |
| `current` | the `Usage` of the written order |
| `expected` | the `Usage` of the plan, on the same inputs |
| `samples` | number of inputs that `current` and `expected` are based on |

## `Usage`

Means per input: `seconds`, `cost`, and `runs` with the number of runs of each check.

## `compare`

`compare(current, other, samples)`

Times two groups or plans as they run in production and returns a `Comparison`. Each input goes to one of the two in turn, so it needs at least two inputs.

## `Comparison`

`current_seconds` and `other_seconds` are the measured mean times per input. `saving` is the share of the current time that the other group avoids, and is negative if it is slower.
