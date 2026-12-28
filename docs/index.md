# anyall

This is a hobby project about the order of the checks in `all` and `any`.

Python runs those checks one by one, and stops as soon as the answer is known. So the order can matter: a quick check that often fails is better placed before a slow one that rarely does. If you know which check that is, write it first and you are done. This project started from the next question: could the code find a good order by itself, from statistics it collects while it runs?

With this package you define your checks once, and then:

- **run** them with `all` or `any`, one by one, only as far as needed
- **explain** the answer: every check that failed, not only the first
- **profile** them: how long each takes, how often it fails, and how the checks relate
- **plan** them: which check to run next, given what is already known

!!! note "Not released yet"
    Defining, explaining and profiling checks is meant to stay as it is. Plans and self-tuning are [experimental](stability.md).

## What to expect

This was built out of interest, to see if it could be built. It is not meant to give large speed-ups in production.

The order of checks is usually far down the list of things to optimise. Before you look at it, ask:

1. Do you need the check at all?
2. Can the check itself be faster?
3. Do you already know a better order? Then write it that way.

In the [measurements](results.md), another order sometimes saved a lot and often saved nothing. The package also adds a few microseconds per input, so very quick checks get slower.

In short:

```python
--8<-- "tests/usage/test_start.py:define"
```

`all(valid(user))` gives the answer, and `valid(user).explain()` shows what every check returned.

## Where to go

| You want to | Read |
| --- | --- |
| try it in five minutes | [Getting started](start.md) |
| learn all of it with one example | [Tutorial](tutorial.md) |
| solve something specific | [Common patterns](patterns.md) |
| use it in code you already have | [Move to checks](migrate.md) |
| look up a function or an attribute | [Reference](reference.md) |
| know how it finds an order | [How it works](how-it-works.md) |
| know what can still change | [Stable and experimental](stability.md) |
| see what was measured, also without any gain | [Results](results.md) |

The guides go deeper into one subject each: [profiling](guide.md), [plans](plans.md), [async checks](async.md), [self-tuning](self-tuning.md) and [results as data](data.md).
