---
name: anyall
description: Explain, measure and order the checks in all() and any() with the Python package anyall. Use when code imports anyall, or when someone wants to see every check that failed, find a better order for slow or paid checks, or run async checks one by one or together.
---

<!-- Written by `python -m anyall skill`. Run it again after an update of anyall, instead of editing this. -->

# anyall

Python runs the checks in `all` and `any` one by one, and stops as soon as the answer is known. So the order can matter. Anyall shows what each check returned, measures the checks and suggests an order. It gives the same answer as the checks themselves.

This describes the version of anyall that it came with. The full documentation is at <https://valentincalomme.github.io/anyall/>.

## First ask whether it is needed

Most code doesn't need anyall. Use plain Python when:

- It is clear which check is quick and often decides. Write that one first.
- All checks are quick, such as comparisons. `checks` adds a few microseconds per input, which is more than they take.
- A test compares values. Plain `assert`, or `subtests` in pytest 9, shows the values, and `explain()` doesn't.

It fits when people need to see every check that failed, or when a check is slow or paid and it isn't clear what should go first.

## Use checks

```python
from anyall import check, checks, some


def has_lines(order):
    return len(order["lines"]) > 0


def is_paid(order):
    return order["paid"]


def has_credit(order):
    return order["credit"] > 0


@check(after=has_lines)
def first_line_in_stock(order):
    return order["lines"][0]["stock"] > 0


can_ship = checks(has_lines, some(is_paid, has_credit), first_line_in_stock)

order = {"lines": [{"stock": 0}], "paid": False, "credit": 5}
results = can_ship(order)
if not all(results):
    print(results.explain())
```

- A check takes one input, and its result counts as true or false. Put several values in one object.
- Pass the results to the builtin `all` or `any`. `if can_ship(order):` raises an error.
- Keep `results` in a variable. `explain()` then only runs the checks that have no result yet.
- Use `after` when a check breaks or makes no sense unless another one passed.
- `some` passes if one part passes, and `every` if all parts pass.
- Give checks a name with `def`. A `lambda` is hard to recognise in a report.
- Checks must not change anything. Measuring and explaining run checks that would otherwise be skipped.

## Find a better order

1. Collect inputs that look like those in production. A few hundred is a good start.
2. Print `profile(all, can_ship, samples)`, or pass `any` if that is what the code uses. It runs every check on every input.
3. If it suggests another order, copy that into the code. Nothing changes by itself.
4. Confirm it with `compare(all, can_ship, other, samples)`, which times both versions.
5. If the saving is small, keep the order that reads best.

An order can change which problem is found first. Look out for access checks, and for messages that people see.

## What can still change

`checks`, `check` with `after`, `some`, `every`, `explain()`, `profile` and `compare` are stable from version 0.1.0. The rest is experimental, and can change in any release:

| Part | What it does |
| --- | --- |
| `plan` | Chooses the next check from earlier results, time and cost |
| `tune` | Keeps measuring in production, and changes the order itself |
| `aio` | The same for async checks, with `aio.checks` and `await aio.all(...)` |
| `python -m anyall find src` | Lists conditions in the code where the order may matter |

Pin the exact version of anyall when you use one of these.

## Ask before you

- Run `profile`, `plan` or `compare` with checks that call a paid API or a production database. They call it for every input.
- Use `tune`. Some inputs then take longer, because it tries every check on them.
- Change the order of checks that decide about access, or that raise an error.
- Move existing conditions to `checks` only for speed. Show a measurement first.

## More

- [Common patterns](https://valentincalomme.github.io/anyall/guides/patterns/), such as messages, settings and logs
- [Move to checks](https://valentincalomme.github.io/anyall/guides/migrate/), for code that exists
- [Plan paid and slow checks](https://valentincalomme.github.io/anyall/guides/plans/)
- [Async checks](https://valentincalomme.github.io/anyall/guides/async/)
- [Reference](https://valentincalomme.github.io/anyall/reference/python/), with every name
- [Problems and solutions](https://valentincalomme.github.io/anyall/guides/problems/), with every error message

`python -m anyall skill` writes these instructions to `.agents/skills` and `.claude/skills`.
