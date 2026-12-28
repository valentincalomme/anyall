# predicate-profiler

This package helps you write faster and cheaper code for your own use case. It measures your checks on your data, and tells you which order, plan or mix of parallel calls suits them.

Real code often has to check several things at once: is this order valid, may this reply be sent, is this page worth keeping? `all` and `any` give you one answer, and two problems. They do not say what failed, and they run the checks in the order you wrote them, even when a slow or paid check could have been skipped.

With this package you define your checks once, and then:

- **run** them with `all` or `any`, one by one, only as far as needed
- **explain** the answer: every check that failed, not only the first
- **profile** them: how long each takes, how often it fails, and how the checks relate
- **plan** them: which check to run next, given what is already known

!!! note "Prototype"
    The name and the API can still change.

## Define your checks once

A check is a function that takes one input. Calling `checks(...)` with an input gives an iterable of results for `all` or `any`. Each check only runs when its result is asked for.

```python
--8<-- "tests/usage/test_orders.py:define"
```

## Explain an answer

`all` stops at the first failure. `explain` runs the checks that are left and shows every result. No check runs twice.

```python
--8<-- "tests/usage/test_explaining.py:explain"
```

## Ask for a better order

Say whether you use `all` or `any`, because the best order for one is often a bad order for the other.

```python
--8<-- "tests/usage/test_orders.py:profile"
```

With these 100 orders, the report looks like this:

```text
order_checks: 3 checks for all, 100 samples

check             mean  fails  time/fails
has_lines      0.79 µs  20.0%     3.93 µs
in_stock       1.09 ms  40.0%     2.73 ms
address_valid  4.10 ms   0.0%       never

current order  4.16 ms
best order     2.51 ms  (40% less time)

suggested: checks(has_lines, in_stock, address_valid)

related checks
  when in_stock fails, has_lines fails 0% of the time (20% overall, 40 inputs)
  when in_stock passes, has_lines fails 33% of the time (20% overall, 60 inputs)
```

The package never changes the order by itself, unless you turn on [self-tuning](self-tuning.md). You copy the suggested line into your code, so the change shows up in review like any other.

- [Move to checks](migrate.md): find conditions where the order may matter, and move them if you want to.
- [Profile your checks](guide.md): checks that rely on each other, relations, and what to watch out for.
- [Plan paid and slow checks](plans.md): branch on earlier results and on properties of the input.
- [Fan out or wait](async.md): async checks, one by one or together.
- [Self-tuning](self-tuning.md): follow changes in speed while your code runs.
- [How it works](how-it-works.md): how the best order and the best plan are found.
- [Results](results.md): predicted and measured savings.
- [Reference](reference.md): all public names.
