# Profile your checks

## Choose the sample

Use inputs that look like those in production. A sample with too few rejected inputs gives a different answer than the real mix would.

Profiling runs every check on every input, so:

- checks must not change anything, including the input itself
- every database or API that a check calls is called once per sample input

## Checks that rely on each other

Some checks only work once another has passed. Say so with `after`:

```python
--8<-- "tests/usage/test_orders.py:after"
```

The profiler only suggests orders that respect this, and `all_of` refuses an order that does not:

```python
--8<-- "tests/usage/test_orders.py:wrong-order"
```

In an `any_of`, a check with `after` runs once the other check did not pass.

## How checks relate

A report also lists checks whose results depend on each other, for example:

```text
when is_polite fails, answers_question fails 9% of the time (47% overall, 653 inputs)
```

If two checks nearly always fail together, one of them may be redundant. `relations` holds the full list.

```python
--8<-- "tests/usage/test_orders.py:relations"
```

## Explain in tests

An explanation is true when the group passes, so a test can assert it. If it fails, pytest shows every check, not only the first that failed.

```python
--8<-- "tests/usage/test_explaining.py:assert"
```

This is what an explanation looks like:

```python
--8<-- "tests/usage/test_explaining.py:output"
```

## Fast or complete

Stopping early and showing every failure cannot be had in the same call, so they are separate. Call the group for the answer, and call `explain` when someone needs to see why. In an `all_of`, only rejected inputs need that second call. An input that passes has no failures to show.

## Combine groups

A group is a check too, so groups can be nested. The profiler treats a nested group as one check. Profile it separately to order its own checks.

```python
--8<-- "tests/usage/test_orders.py:nested"
```

## Confirm the saving

The saving in the report is a prediction. `compare` times two orders as they run in production. Use inputs that were not in the sample.

```python
--8<-- "tests/usage/test_orders.py:compare"
```

This matters most when checks share work, such as a value that the first check to need it loads and caches. The prediction cannot see that a check costs more when it runs first.

## When a new order does not help

- Most inputs pass every check in an `all_of`: every check has to run.
- You need every failure for every rejected input.
- The same check runs over many items. That is a different problem.
