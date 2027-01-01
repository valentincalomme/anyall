# Get started

This page takes about five minutes. You define a few checks, use them, see what failed, and measure them.

## Install

=== "uv"

    ```bash
    uv add anyall
    ```

=== "pip"

    ```bash
    pip install anyall
    ```

You need Python 3.11 or later. It has no dependencies.

## Define your checks

A check is a function that takes one input and says if it is fine. `checks` puts several of them together, in the order to run them:

```python
--8<-- "tests/usage/test_start.py:define"
```

## Use them

Call `valid` with an input, and pass the result to `all` or `any`:

```python
--8<-- "tests/usage/test_start.py:use"
```

`all` stops at the first check that fails, as it always does. The checks after that one do not run.

!!! warning "Do not forget `all` or `any`"
    `if valid(user):` raises an error. Otherwise it would always count as true, also for a user that should be rejected.

## See what failed

`explain` runs the checks that are left, and shows all of them:

```python
--8<-- "tests/usage/test_start.py:explain"
```

```text
--8<-- "tests/usage/explained.txt"
```

## Measure them

`profile` runs every check on a list of sample inputs. Tell it if you use `all` or `any`, because the best order for one is often a bad order for the other.

```python
--8<-- "tests/usage/test_start.py:profile"
```

The report looks like this. Your times will differ.

```text
checks: 3 checks for all, 90 samples

check         mean  fails  time/fails
has_email  0.13 µs  33.3%     0.39 µs
has_name   0.11 µs   0.0%       never
is_new     0.13 µs   0.0%       never

current order  0.33 µs
best order     0.30 µs  (12% less time)

suggested: checks(has_email, has_name, is_new)
note: this saves less than the few microseconds that checks() itself adds; for checks this quick, plain `and` or `or` is faster
```

It suggests to run `has_email` first, because that is the only check that fails in this sample. To use the suggestion, copy it into your code. The package does not change the order by itself.

The note says that it is not worth it here. The difference is 0.03 µs, and using `checks` costs about 4 µs per input. An order only matters when at least one check is slow or paid.

## Next

- The [tutorial](tutorial.md) uses slow checks, where the order does matter, and goes through everything else.
- [Common patterns](../guides/patterns.md) has short solutions, such as a message per check.
- [Problems and solutions](../guides/problems.md) explains every error message.
- [Move to checks](../guides/migrate.md) helps to find such conditions in code you already have.
