# Self-tuning

!!! warning "Experimental"
    `tune` can change in any release. See [Stable and experimental](stability.md).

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
| 200 accounts | 15.3 µs | 17.6 µs | 15.3 µs |
| 20,000 accounts | 381 µs | 283 µs | 273 µs |
| 20,000 accounts, with an index | 11.5 µs | 14.2 µs | 11.5 µs |

- **It can help** when checks take a good part of a millisecond or more, and their speed or results change over time.
- **It makes things slower** when all checks together take a few microseconds. In the first and last phase it was 15% and 23% slower than the best fixed order.
- If nothing changes over time, write a good order once, by hand or with `profile`. That costs nothing afterwards.

## The answer stays the same

- The order respects `after`.
- If a check raises an error that the written order would have avoided, the checks that come earlier in the written order run first. If one of them settles the answer, you get that answer. Otherwise the error is raised.
- An error during exploring is only raised if the order in use would have run into it too.

## Limits

- Statistics are in memory. Every process learns for itself and starts again from the written order after a restart.
- It takes a while to notice a change: 400 and 5,000 inputs in the test above. A higher `explore` or a smaller `window` makes it faster.
- Checks must be read-only, because exploring runs checks that would normally be skipped.
- It chooses one order for all inputs. It does not split on properties of the input, and it does not support async checks yet.
