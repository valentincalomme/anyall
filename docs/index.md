# predicate-profiler

Real code often has to check several things at once: is this order valid, may this reply be sent, is this page worth keeping? `all` and `any` give you one answer, and two problems. They do not say what failed, and they run the checks in the order you wrote them, even when a slow or paid check could have been skipped.

With this package you define your checks once, and then:

- **run** them, with the same answer as `all` and `any`
- **explain** the answer: every check that failed, not only the first
- **profile** them: how long each takes, how often it fails, and how the checks relate
- **plan** them: which check to run next, given what is already known

!!! note "Prototype"
    The name and the API can still change.

## Define your checks once

A check is a function that takes one input. `all_of` combines checks like `all`, and `any_of` like `any`. The result is a function that runs the checks in the order you wrote.

```python
--8<-- "tests/usage/test_orders.py:define"
```

## Explain an answer

Normal calls stop as soon as the answer is known. `explain` runs everything.

```python
--8<-- "tests/usage/test_explaining.py:explain"
```

## Ask for a better order

```python
--8<-- "tests/usage/test_orders.py:profile"
```

With these 100 orders, the report looks like this:

```text
is_valid: all_of, 3 checks, 100 samples

check             mean  fails  time/fails
has_lines      0.53 µs  20.0%     2.64 µs
in_stock       1.08 ms  40.0%     2.71 ms
address_valid  4.09 ms   0.0%       never

current order  4.14 ms
best order     2.51 ms  (40% less time)

suggested: all_of(has_lines, in_stock, address_valid)
```

The package never changes the order by itself. You copy the suggested line into your code, so the change shows up in review like any other.

- [Profile your checks](guide.md): checks that rely on each other, relations, and what to watch out for.
- [Plan paid and slow checks](plans.md): branch on earlier results and on properties of the input.
- [How it works](how-it-works.md): how the best order and the best plan are found.
- [Results](results.md): predicted and measured savings.
- [Reference](reference.md): all public names.
