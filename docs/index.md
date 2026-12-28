# predicate-profiler

`all` and `any` stop at the first check that settles the answer, but they run the checks in the order you wrote them. A slow check that rarely fails can sit in front of a quick one that often does. This package measures your checks on sample inputs and tells you which order is fastest.

!!! note "Prototype"
    The name and the API can still change.

## Define your checks once

A check is a function that takes one input. `all_of` combines checks like `all`, and `any_of` like `any`. The result is a function that runs the checks in the order you wrote.

```python
--8<-- "tests/usage/test_orders.py:define"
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

- [Profile your checks](guide.md): checks that rely on each other, nesting, and what to watch out for.
- [How it works](how-it-works.md): how the best order is found.
- [Results](results.md): predicted and measured savings.
- [Reference](reference.md): all public names.
