---
render_macros: true
---

# Self-tuning

{# The numbers come from benchmarks/results.json, which the scripts next to it write. #}
{% set drift = results.drift %}
{% set moving = results.async_drift %}

!!! warning "Experimental"
    `tune` and `aio.tune` can change in any release. See [Stable and experimental](../stability.md).

A good order can go out of date. A lookup slows down as its table fills and speeds up again once it has an index. A changed regex takes longer. Other inputs start to come in.

`tune` keeps measuring while your code runs, and changes the order when another one is clearly faster. It is an option: `checks` always keeps the order you wrote.

```python
--8<-- "tests/usage/test_self_tuning.py:define"
```

## How it works

It resembles a cache. Your code improves from the values it processes, and what it has learned is limited in size and can expire.

Most inputs run as usual, and nothing is measured. A few are **explored**: all checks run, in random order, even when the answer is already known. Without that, a check at the end would rarely be measured, and nobody would notice that it had become the best one to start with. The statistics cover all combinations of results, so they also show how checks depend on each other.

After every 20 explored inputs, it looks for a better order and switches if that is at least 5% faster. It needs 50 explored inputs before its first change.

```python
--8<-- "tests/usage/test_self_tuning.py:control"
```

Each change is logged to the `anyall` logger.

## What it costs

| | Cost |
| --- | --- |
| Usual input, with three checks | about 1.3 µs more than `checks`, or 5 µs more than a plain `and` |
| Explored input | the time of all the checks that would normally be skipped, plus about 8 µs |
| Search for a better order | about 1 ms at most, during one explored input |

`explore` limits the second and third row together, as a share of the usual time. The default is 0.02, so exploring adds about 2%. The share of inputs to explore adapts to that and never goes above 10%. The first row comes on top.

**An explored input is slower than others**, because it waits for every check. If one slow answer is a problem, choose a fixed order instead.

**Exploring makes extra calls.** For paid checks, set `minimise="cost"` and give each check a [cost](plans.md). `explore` then limits the extra cost instead of the extra time.

## Does it help?

This test checks new accounts against a SQLite table and a list of blocked words. The table grows, and then gets an index. The fixed order was the best one at the start.

| Phase | Fixed order | Self-tuning | Always the best order |
| --- | --- | --- | --- |
| 200 accounts | {{ number(drift["200 accounts"].fixed_us, 1) }} µs | {{ number(drift["200 accounts"].self_tuning_us, 1) }} µs | {{ number(drift["200 accounts"].best_us, 1) }} µs |
| 20,000 accounts | {{ number(drift["20,000 accounts"].fixed_us) }} µs | {{ number(drift["20,000 accounts"].self_tuning_us) }} µs | {{ number(drift["20,000 accounts"].best_us) }} µs |
| 20,000 accounts, with an index | {{ number(drift["with an index"].fixed_us, 1) }} µs | {{ number(drift["with an index"].self_tuning_us, 1) }} µs | {{ number(drift["with an index"].best_us, 1) }} µs |

- **It can help** when checks take a good part of a millisecond or more, and their speed or results change over time.
- **It makes things slower** when all checks together take a few microseconds. In the first and last phase it was {{ change(drift["200 accounts"].best_us, drift["200 accounts"].self_tuning_us) }} and {{ change(drift["with an index"].best_us, drift["with an index"].self_tuning_us) }} slower than the best fixed order.
- If nothing changes over time, write a good order once, by hand or with `profile`. That costs nothing afterwards.

## The answer stays the same

- The order respects `after`.
- If a check raises an error that the written order would have avoided, the checks that come earlier in the written order run first. If one of them settles the answer, you get that answer. Otherwise the error is raised.
- An error during exploring is only raised if the order in use would have run into it too.

## Limits

- Statistics are in memory. Every process learns for itself and starts again from the written order after a restart.
- It takes a while to notice a change: {{ number(drift["20,000 accounts"].changed_after) }} and {{ number(drift["with an index"].changed_after) }} inputs in the test above. A higher `explore` or a smaller `window` makes it faster.
- Checks must be read-only, because exploring runs checks that would normally be skipped.
- It chooses one order for all inputs. It does not split on properties of the input.

## Async checks

[Async checks](async.md) have more to choose: the order, and which checks run at the same time. Use `aio.tune` for them:

```python
--8<-- "tests/usage/test_waiting.py:tune"
```

It explores in the same way, one check at a time. What differs is that it does not trust the prediction. Running checks together can make a busy service slower, and the prediction does not see that. The reverse also happens: if the way in use keeps the service busy, every check is slow, and a way with fewer calls looks slower than it would be.

So another way first gets a **trial**. It takes turns with the way in use, about 50 inputs each, until 100 inputs of both are timed. It only stays if it is at least 5% faster. The trials always include the way with the fewest calls, even if it is predicted to be slower.

If inputs suddenly take 1.5 times longer or shorter than when the way in use was new, the old statistics are dropped and the next trial starts at once.

To see what it is doing:

```python
--8<-- "tests/usage/test_waiting.py:tune-info"
```

### What it costs

- A usual input takes about 1.7 µs more than with `aio.checks`. That is little compared with a database call.
- An explored input waits for all checks, one by one. `explore` limits this as described above.
- A trial that is lost costs time as well. The next one waits until that time is within `explore` too, and at least 1,000 inputs. So with the default, exploring and trials together add about 4%. While the first way is still being tested, or just after a change, it can be more.

Trials only happen when it minimises time. With `minimise="cost"` it changes at once, because the cost of a call is known.

### Does it help?

The same four queries as in [Fan out or wait](async.md#what-to-expect) ran on a PostgreSQL database that changed three times. One set of self-tuning checks went through all phases, with `parallel=4`. It saw twice as many orders as the others in each phase, so its first half shows how it got used to a change.

| Phase | Written order | Plan made for this phase | Self-tuning, first half | Self-tuning, second half |
| --- | --- | --- | --- | --- |
| 5 ms away, one order at a time | {{ number(moving["5 ms away, 1 at a time"].written_ms, 1) }} ms | {{ number(moving["5 ms away, 1 at a time"].plan_ms, 1) }} ms | {{ number(moving["5 ms away, 1 at a time"].first_half_ms, 1) }} ms | {{ number(moving["5 ms away, 1 at a time"].second_half_ms, 1) }} ms |
| 5 ms away, 16 at a time | {{ number(moving["5 ms away, 16 at a time"].written_ms, 1) }} ms | {{ number(moving["5 ms away, 16 at a time"].plan_ms, 1) }} ms | {{ number(moving["5 ms away, 16 at a time"].first_half_ms, 1) }} ms | {{ number(moving["5 ms away, 16 at a time"].second_half_ms, 1) }} ms |
| Same machine, 16 at a time | {{ number(moving["0 ms away, 16 at a time"].written_ms, 1) }} ms | {{ number(moving["0 ms away, 16 at a time"].plan_ms, 1) }} ms | {{ number(moving["0 ms away, 16 at a time"].first_half_ms, 1) }} ms | {{ number(moving["0 ms away, 16 at a time"].second_half_ms, 1) }} ms |
| Same machine, one at a time | {{ number(moving["0 ms away, 1 at a time"].written_ms, 1) }} ms | {{ number(moving["0 ms away, 1 at a time"].plan_ms, 1) }} ms | {{ number(moving["0 ms away, 1 at a time"].first_half_ms, 1) }} ms | {{ number(moving["0 ms away, 1 at a time"].second_half_ms, 1) }} ms |

- When the database was far away it learned to run everything together, after about 1,300 orders.
- **It can also be slower than doing nothing.** In the third phase it kept running everything together for a while, although that had become the wrong choice.
- If your service does not change much, make a plan once and use that.

### Limits

- It handles up to seven checks.
- Use it from one event loop.
- It needs a steady flow of inputs. With a few per minute it takes hours to learn anything.
