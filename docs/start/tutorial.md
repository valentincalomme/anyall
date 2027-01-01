# Tutorial

In this tutorial you decide which orders a web shop accepts. You start with plain checks, and then explain, measure, reorder and plan them. At the end you let them tune themselves. It takes about half an hour.

The code on this page forms one script. You can paste it into a file piece by piece and run it. The slow services are imitated with `sleep`, so you need nothing else. If you have not installed the package yet, see [Get started](index.md#install).

## 1. Make some orders

You need inputs to work with. These are made up, but in your own code you would use real ones.

```python
--8<-- "tests/usage/test_tutorial.py:orders"
```

An order is wrong if it has no lines, an unknown customer (0) or a postcode that does not exist (0).

## 2. Write the checks

Every check is a function that takes an order and returns `True` if the order is fine:

```python
--8<-- "tests/usage/test_tutorial.py:checks"
```

Two things are new here:

- `@check(after=known_customer)` says that `within_credit` only makes sense for a known customer. It never runs before `known_customer` has passed. Checks without such a rule need no decorator.
- `name="valid"` is the name in reports.

The order is one that you might write without thinking about it: first what is on the form, then the services.

## 3. Use them

```python
--8<-- "tests/usage/test_tutorial.py:run"
```

This prints `rejected`. `all` asks for one result at a time and stops at the first `False`. Here that is `within_credit`, so `in_stock` never ran.

## 4. See everything that is wrong

A customer would like to hear about all problems at once:

```python
--8<-- "tests/usage/test_tutorial.py:explain"
```

```text
passed   has_lines
passed   address_exists
passed   known_customer
failed   within_credit
failed   in_stock
```

`results` remembers what `all` already found out. So `explain` only had to run `in_stock`, and the address service was not called twice.

## 5. Measure

Is this a good order? Run all checks on a sample to find out:

```python
--8<-- "tests/usage/test_tutorial.py:profile"
```

```text
valid: 5 checks for all, 300 samples

check                mean  fails  time/fails
has_lines         0.49 µs  12.3%     3.99 µs
within_credit   579.16 µs  23.8%     2.43 ms
in_stock          1.08 ms  23.7%     4.57 ms
known_customer  578.25 µs   6.3%     9.13 ms
address_exists    3.09 ms   2.0%   154.28 ms

current order  4.32 ms
best order     3.04 ms  (30% less time)

suggested: checks(has_lines, known_customer, within_credit, in_stock, address_exists)

related checks
  when has_lines fails, in_stock fails 0% of the time (24% overall, 37 inputs)
  when in_stock fails, has_lines fails 0% of the time (12% overall, 71 inputs)
```

This is how to read it:

- **mean** is the time of one run, and **fails** is how often the check rejects an input.
- **time/fails** is the time it takes to reject one input. A low number means that the check is good at the front.
- `address_exists` is slow and rejects almost nothing. It is the worst check to start with, and it was second.
- `known_customer` stays in front of `within_credit`, although its own number is worse. That is the `after` rule.
- **related checks** shows results that depend on each other. An order without lines is always in stock, so these two never fail together.

## 6. Check the prediction

The 30% is worked out from separate timings. `compare` measures it, on orders that were not in the sample:

```python
--8<-- "tests/usage/test_tutorial.py:compare"
```

```text
current  4.41 ms
other    3.48 ms  (21% less time)
```

It is less than predicted. Each version got 150 random orders, and those differ from the sample and from each other. More orders give a steadier number.

If the gain is worth it to you, copy the suggested line into your code. If not, keep the order you had. You could also have found this order by hand, by putting the slowest check last.

## 7. Checks that cost money

Some checks cost more than time. Say what one call costs with `cost`, in any unit you like:

```python
--8<-- "tests/usage/test_tutorial.py:nested"
```

`some` combines two checks into one that passes if at least one of them does. There is also `every`.

A [plan](../guides/plans.md), which is still [experimental](../stability.md), can use what it already knows to decide what to run next. Ask for the lowest cost:

```python
--8<-- "tests/usage/test_tutorial.py:plan"
```

```text
payable: 30% less cost, checked on 150 samples

mean per input            current  planned
runs of passes_screening     1.00     0.61
runs of paid_by_card         0.92     1.00
runs of on_account           0.45     0.49
time                      0.43 µs  0.37 µs
cost                      0.01229  0.00856

def payable(x):
    if paid_by_card(x):
        yield True
        yield passes_screening(x)
    else:
        if on_account(x):
            yield True
            yield passes_screening(x)
        else:
            yield False
```

The plan first finds out if the order can be paid. The expensive screening then runs for 61% of the orders instead of all of them. The function at the end shows exactly what it does, and you can paste it into your code. You can also use the plan directly:

```python
--8<-- "tests/usage/test_tutorial.py:planned"
```

## 8. Let the order follow changes

The best order today may not be the best one next year, when the tables are larger or the prices are different. [Self-tuning](../guides/self-tuning.md), also experimental, keeps measuring while your code runs:

```python
--8<-- "tests/usage/test_tutorial.py:tune"
```

```text
5,000 inputs, 265 explored (now 4.8%, adding 2.0%)
written order  cost 0.01217
order in use   cost 0.00879  (1 changes, 200 explored inputs kept)

in use: checks(some(paid_by_card, on_account), passes_screening)
```

It started with the written order and changed it once. To learn, it ran every check on 265 of the 5,000 orders. That is called exploring, and it added about 2% to the cost. Whether that is worth it depends on your checks, so read [what it costs](../guides/self-tuning.md#what-it-costs) first.

## 9. Checks that wait

If your checks use `await`, you have one more choice: run them one by one, or at the same time. This is a separate script:

```python
--8<-- "tests/usage/test_tutorial.py:async"
```

```text
True
checks: 38% less time, checked on 50 samples

mean per input                   measured  predicted  calls
  current                         4.16 ms    4.16 ms   1.96
  in_stock, then address_exists   3.23 ms    3.21 ms   1.68
* address_exists + in_stock       2.56 ms    2.46 ms   2.00

suggested: aio.checks(aio.together(address_exists, in_stock))
```

Running both together is fastest. Running `in_stock` first makes fewer calls. If calls are what you want to save, set a limit, such as `calls=1.8`. See [Fan out or wait](../guides/async.md).

## 10. Keep the numbers

Everything you printed is also available [as data](../guides/data.md). Save the profile to compare it with a later one:

```python
--8<-- "tests/usage/test_tutorial.py:json"
```

## What you have seen

| Step | Use it when |
| --- | --- |
| `checks` with `all` or `any` | you want to define conditions once |
| `explain` | someone needs to know what failed |
| `profile` and `compare` | a check is slow, and you cannot tell which order is best |
| `plan` | checks cost money, or are nested |
| `aio` | checks wait for something else |
| `tune` | speed or results change over time |

Most code needs only the first two, or none of this. [Common patterns](../guides/patterns.md) shows short solutions for daily use.
