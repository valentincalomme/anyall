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

The profiler only suggests orders that respect this, and `checks` refuses an order that does not:

```python
--8<-- "tests/usage/test_orders.py:wrong-order"
```

If the other check failed, this one does not run and gives no result. That suits `all`, which has stopped by then.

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

Use the explanation as the message of an assertion. A failing test then shows every check, not only the first that failed.

```python
--8<-- "tests/usage/test_explaining.py:assert"
```

This is what an explanation looks like:

```python
--8<-- "tests/usage/test_explaining.py:output"
```

## Fast or complete

Speed comes from stopping early, and a full explanation needs every result. You do not have to choose up front: keep the results in a variable, pass them to `all`, and call `explain` only if someone needs to see why. The results remember what already ran, so only the rest is added.

Results are not an answer by themselves. `if order_checks(order):` raises an error, so that a forgotten `all` does not go unnoticed.

## Nest checks

`any_of` and `all_of` combine checks into one that you can use inside others. A profile treats it as one check. A plan looks inside and can run its parts at different moments.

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

- Most inputs pass every check with `all`: every check has to run.
- You need every failure for every rejected input.
- The checks themselves take microseconds. The iterable adds about 4 µs per input with three checks.
- The same check runs over many items. That is a different problem.
