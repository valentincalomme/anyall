---
render_macros: true
---

# Fan out or wait

{# The numbers come from benchmarks/results.json, which the scripts next to it write. #}
{% set database = results.postgres %}

!!! warning "Experimental"
    Everything in `aio` can change in any release. See [Stable and experimental](../stability.md).

When checks wait for a database or an API, there is a choice that ordinary checks do not have. Run them one by one, and you never make a call you did not need. Run them together, and you wait less, but some calls turn out to be wasted. Often the best answer is in between.

## Define async checks

`aio.checks` works like `checks`. The checks run one by one, except for those inside `aio.together(...)`. Python's `all` and `any` cannot wait for async results, so use `aio.all` and `aio.any`.

```python
--8<-- "tests/usage/test_waiting.py:define"
```

`some` and `every` don't take async checks yet. So you can't say that one of two async checks has to pass, other than in a check of your own that waits for both.

As soon as one check settles the answer, the others in the same group are cancelled. A check with `after` never starts before the check it relies on has passed. Ordinary functions are allowed too, but they block everything else while they run.

Explaining works as before, and only runs what has no result yet:

```python
--8<-- "tests/usage/test_waiting.py:explain"
```

## Let a plan choose

```python
--8<-- "tests/usage/test_waiting.py:plan"
```

The plan looks for the fastest way to run the checks within your limits:

- `calls` limits the mean number of calls per input
- `cost` does the same for the `cost` of each check
- `parallel` limits how many checks run at once
- `clients` is how many inputs you normally handle at the same time

It first measures each check on its own and predicts how every combination would do. It then runs the most promising ones for real, because a busy service slows down in ways that no prediction sees. The report shows both times, and you copy the suggested line.

## Let the checks tune themselves

A plan is right for the moment you made it. A database gets busier, or moves further away, and then another way can be faster. `aio.tune` keeps measuring while your code runs, and changes the order and which checks run together:

```python
--8<-- "tests/usage/test_waiting.py:tune"
```

By default, it never runs more checks at once than the largest group you wrote. If you wrote them one by one, it only changes the order. Set `parallel` to allow more, for example `parallel=3`. Any of the checks can then run at the same time, so none of them may share a connection.

[Self-tuning for async checks](self-tuning.md#async-checks) explains how it decides and what it costs.

## What to expect

This is the outcome for four queries on a PostgreSQL database, with the time per order. All figures are in the [results](results.md#fan-out-or-wait).

| Situation | What the plan chose | Time |
| --- | --- | --- |
| 5 ms away, one order at a time | everything together | {{ number(database["5 ms away, 1 at a time"].tried.written_ms, 1) }} to {{ number(database["5 ms away, 1 at a time"].tried.plan_ms, 1) }} ms |
| 5 ms away, 16 orders at a time | two one by one, then two together | {{ number(database["5 ms away, 16 at a time"].tried.written_ms, 1) }} to {{ number(database["5 ms away, 16 at a time"].tried.plan_ms, 1) }} ms |
| Same machine, 16 orders at a time | one by one, in a better order | {{ number(database["0 ms away, 16 at a time"].tried.written_ms, 1) }} to {{ number(database["0 ms away, 16 at a time"].tried.plan_ms, 1) }} ms |
| Same machine, one order at a time | no change | {{ number(database["0 ms away, 1 at a time"].tried.written_ms, 1) }} ms |

- **Together** pays off when most of the time is spent waiting, and the service has room to spare.
- **One by one** pays off when the service itself is the bottleneck. Extra calls then slow down everyone, including yourself.

## Limits

- Give each check inside `aio.together` its own database connection or session, for example from a pool. Many libraries allow only one query at a time on each.
- `aio.plan` handles up to seven checks.
- It needs many calls: each check once per sample, and then up to five options and the current way on half of the samples. For paid checks, use a small sample, or set `trials=0` to trust the prediction.
- It runs on `asyncio`. Splitting on properties of the input is not available for async checks.
