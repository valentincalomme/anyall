---
render_macros: true
---

# Profile your checks

{# The numbers come from benchmarks/results.json, which the scripts next to it write. #}
{% set usual = results.extracted_pages["as in the pipeline"] %}
{% set fastest = results.extracted_pages.fastest %}

A profile measures your checks and suggests an order. The examples on this page use these checks:

```python
--8<-- "tests/usage/test_orders.py:define"
```

Run every check on a list of sample inputs, and print the report:

```python
--8<-- "tests/usage/test_orders.py:profile"
```

[Step 5 of the tutorial](../start/tutorial.md#5-measure) explains how to read it.

## Choose the sample

Use inputs that look like those in production. A sample with too few rejected inputs gives a different answer than the real mix would.

Profiling runs every check on every input, so:

- checks must not change anything, including [the input itself](#checks-that-change-their-input)
- every database or API that a check calls is called once per sample input

## Checks that rely on each other

Some checks only work once another has passed. Say so with `after`:

```python
--8<-- "tests/usage/test_orders.py:after"
```

The profiler only suggests orders that respect this, and `checks` refuses an order that does not:

```python
--8<-- "tests/usage/test_orders.py:wrong-order"
```

If the other check failed, this one does not run and gives no result. That suits `all`, which has stopped by then.

## Checks that change their input

A check that edits its input changes what the next check sees. Another order can then give another answer, and the package cannot notice that. This also holds for plans, async checks and self-tuning.

It happens in real code. Four text filters behind the FineWeb dataset run one after the other, and one of them removes lines from the text. The [fastest order](results.md#the-same-filters-as-the-real-pipeline-runs-them) took {{ change(usual.ms_per_page, fastest.ms_per_page) }} less time, but changed {{ percent((fastest.lost + fastest.added) / usual.kept, 1) }} of the pages that were kept.

Split such a function in two: a check that only looks, and a step that edits the input afterwards. If that is not possible, keep the order you have.

## How checks relate

A report also lists checks whose results depend on each other, for example:

```text
when is_polite fails, answers_question fails 9% of the time (47% overall, 653 inputs)
```

If two checks nearly always fail together, one of them may be redundant. `relations` holds the full list.

```python
--8<-- "tests/usage/test_orders.py:relations"
```

## Nested checks

A profile treats [`some` and `every`](patterns.md#accept-one-of-several-conditions) as one check, and only looks for the best place for the whole group. A [plan](plans.md) looks inside and can run its parts at different moments.

## Confirm the saving

The saving in the report is a prediction. `compare` times two orders as they run in production. Use inputs that were not in the sample.

```python
--8<-- "tests/usage/test_orders.py:compare"
```

This matters most when checks share work, such as a value that the first check to need it loads and caches. The prediction cannot see that a check costs more when it runs first.

## When a new order does not help

- Most inputs pass every check with `all`: every check has to run.
- You need every failure for every rejected input.
- The checks themselves take microseconds. The iterable adds about 4 µs per input with three checks.
- The same check runs over many items. That is a different problem.
