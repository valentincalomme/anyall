# Stable and experimental

Some parts of this package are settled, and others are still being tried out. This page says which are which, and what you can expect of each. It applies from version 0.1.0, not to trial versions such as 0.1.0rc0.

| Stable | Experimental |
| --- | --- |
| [`checks`](reference/python.md#checks), [`some`](reference/python.md#some), [`every`](reference/python.md#every) and [`check`](reference/python.md#check) with `after` | [`plan`](reference/python.md#plan_1), and `cost` in `check` |
| `explain()` | [`tune`](reference/python.md#tune) |
| [`profile`](reference/python.md#profile) and [`compare`](reference/python.md#compare) | [`aio.plan`](reference/python.md#aioplan) and [`aio.tune`](reference/python.md#aiotune) |
| running [async checks](guides/async.md): `aio.checks`, `aio.together`, `aio.all`, `aio.any` and `aio.compare` | the command [`python -m anyall find`](guides/migrate.md#find-conditions-to-look-at) |

A class belongs with the function that returns it. The [reference](reference/python.md) marks every experimental name, and so does its docstring, which your editor and `help()` show.

## Stable

Code that uses a stable name keeps working. If a name has to change or go, the old way first gives a `DeprecationWarning` for at least one minor release, such as from 0.3 to 0.4. The changelog says what to use instead.

This also holds for the attributes in the reference, and for the names in [`dict()` and `json()`](guides/data.md). New attributes, names and optional arguments can be added at any time.

## Experimental

An experimental part can change or go in any release, without a warning first. The changelog does list it. If you use one, pin the exact version of the package.

Experimental does not mean untested. These parts give the same answers as the checks you wrote, and the tests cover that. What is not settled is their names and arguments, how they choose, and whether they are useful enough to keep.

A part becomes stable when it has been useful in real code and its names have not needed a change since.

## Never promised

- The text that `print` shows. Use [data](guides/data.md) if a program has to read it.
- Which order is suggested. A new release can find a better one.
- How long anything takes.
- Names that start with an underscore, and attributes that are not in the reference.
