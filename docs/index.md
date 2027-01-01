---
title: anyall
hide:
  - navigation
  - toc
  - path
---

<div class="hero" markdown>

![Logo of anyall: a clipboard with a list of checks, where arrows move one to the top](assets/logo.png)

# anyall

**Explain, measure and order the checks in `all` and `any`.** A hobby project, built to see if it could be built.

[Get started](start/index.md){ .md-button .md-button--primary }
[Guides](guides/index.md){ .md-button }

</div>

Python runs the checks in `all` and `any` one by one, and stops as soon as the answer is known. So the order can matter: a quick check that often fails is better placed before a slow one that rarely does. If you know which check that is, write it first and you are done. This project started from the next question: could the code find a good order by itself, from statistics it collects while it runs?

You define your checks once:

```python
--8<-- "tests/usage/test_start.py:define"
```

`all(valid(user))` gives the answer, and `valid(user).explain()` shows what every check returned:

```text
--8<-- "tests/usage/explained.txt"
```

## What it does

<div class="grid cards" markdown>

- :lucide-list-checks:{ .lg .middle } **Explains the answer**

    ---

    See every check that failed, not only the first. Checks that already ran don't run again.

    [Get started](start/index.md#see-what-failed)

- :lucide-timer:{ .lg .middle } **Measures your checks**

    ---

    See how long each one takes, how often it fails and how they relate, with a suggestion for the order.

    [Profile your checks](guides/profile.md)

- :lucide-hourglass:{ .lg .middle } **Handles checks that wait**

    ---

    Run checks that call a database or an API one by one, or at the same time. [Experimental](stability.md).

    [Fan out or wait](guides/async.md)

- :lucide-git-fork:{ .lg .middle } **Plans the next check**

    ---

    Let it depend on earlier results and on the input. [Experimental](stability.md).

    [Plan paid and slow checks](guides/plans.md)

- :lucide-refresh-cw:{ .lg .middle } **Tunes itself**

    ---

    Keep measuring while the code runs, and change the order when another one is faster. [Experimental](stability.md).

    [Self-tuning](guides/self-tuning.md)

- :lucide-braces:{ .lg .middle } **Gives you the data**

    ---

    Every result can be printed, or passed on as plain Python data or JSON.

    [Use results as data](guides/data.md)

</div>

## What to expect

This is not meant to give large speed-ups in production. The order of checks is usually far down the list of things to optimise. Before you look at it, ask:

1. Do you need the check at all?
2. Can the check itself be faster?
3. Do you already know a better order? Then write it that way.

In the [measurements](guides/results.md), another order sometimes saved a lot and often saved nothing. The package also adds a few microseconds per input, so very quick checks get slower.

## Where to start

- **New here?** [Get started](start/index.md) takes five minutes. The [tutorial](start/tutorial.md) goes through everything with one example.
- **Something to do?** Each [guide](guides/index.md) is about one subject, and [common patterns](guides/patterns.md) has short solutions.
- **An error you don't understand?** See [problems and solutions](guides/problems.md).
- **Looking something up?** The [reference](reference/index.md) has every function, attribute and option.
- **Want to help?** [Contributing](contributing/index.md) explains how to report a problem or change something.

## Every example runs

The code on this site comes from `tests/usage`, and is included when the site is built. The test suite runs all of it. It also compares what the examples in [Get started](start/index.md) and the [tutorial](start/tutorial.md) print with the output on those pages, except for the numbers that were measured.
