# Reference

## `check`

`@check` or `@check(after=other)`

Marks a function as a check. The function itself is returned unchanged. `after` takes one check or several that must have run without settling the answer before this one may run. Functions without `after` work without the decorator.

## `all_of`

`all_of(*checks, name=None)`

Returns a `Group` that is true if every check passes, and stops at the first that fails. `name` is shown in reports.

## `any_of`

`any_of(*checks, name=None)`

Returns a `Group` that is true if at least one check passes, and stops at the first that does.

## `Group`

Checks combined by `all_of` or `any_of`. Call it with an input to get `True` or `False`. `checks` holds the checks in order.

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

## `compare`

`compare(current, other, samples)`

Times two groups as they run in production and returns a `Comparison`. Each input goes to one of the two in turn, so it needs at least two inputs.

## `Comparison`

`current_seconds` and `other_seconds` are the measured mean times per input. `saving` is the share of the current time that the other group avoids, and is negative if it is slower.
