# Move to checks

Most code does not need this package. `all`, `any`, `and` and `or` stop as soon as the answer is known, so often it is enough to put the check that is fast and often fails first, by hand.

This page helps you find conditions where the order may matter. It then shows how to move them to `checks`, if you want to measure them, see everything that failed, or try a plan or self-tuning.

## Is the order your problem?

First ask the simpler questions. Do you need the check at all? Can the slow check itself be faster? Either can gain more than a better order.

If one order is clearly better, write it down by hand and you are done:

```python
--8<-- "tests/usage/test_migrating.py:by-hand"
```

Moving to `checks` can be useful in two cases.

**You want to know which order is best, and cannot tell by looking.** All of these have to be true for it to matter:

- There are at least two checks, and one is slow or paid: it calls a database, an API, a language model or another program.
- Another check could run before the slow one.
- Inputs regularly fail with `all`, or pass with `any`. Otherwise every check has to run anyway.

Checks that use `await` have a second way to save time: several can [wait at the same time](async.md). That also helps when every check passes.

The iterable adds about 4 µs per input with three checks. To win that back, a check of 1 ms has to be skipped for 0.4% more of the inputs. A check of 10 µs has to be skipped for 40% more.

**You want to see everything that failed.** Then speed does not matter, and `explain` is the reason to move.

## Find conditions to look at

!!! warning "Experimental"
    This command and its output can change in any release. See [Stable and experimental](../stability.md).

This command reads your code and lists places with several checks. A place in the list is a reason to look, not a reason to move it. It never runs or imports the code.

```bash
python -m anyall find src
```

<img class="recording" src="../../assets/recordings/find.gif" alt="A terminal that shows a file with two conditions, and then runs the command. It lists can_ship as worth a look, because a request over the network runs before a cheap check">

Take this longer file as an example:

```python
--8<-- "tests/usage/shop_before.py"
```

The command prints:

```text
--8<-- "tests/usage/shop_report.txt"
```

It looks inside the functions that a check calls, also in other files that you pass. It finds:

- conditions with `and` or `or`
- several early `return`, `raise` or `continue` statements in a row
- `all` or `any` over a list of checks

| Group | Meaning | Option to show it |
| --- | --- | --- |
| worth a look | a slow check runs before one that could go first | always shown |
| unclear | the command cannot tell how slow a check is | `--unclear` |
| to leave as they are | every check is cheap, or the slow one already has the best place | `--leave` |
| tests with several asserts in a row | the first failure hides the others | `--tests` |

Speeds are guesses, based on names such as `httpx.get` or `db.execute`. If you know that a function is slow, say so with `--slow`, as often as you need:

```bash
python -m anyall find src --slow in_stock --slow has_permission
```

<img class="recording" src="../../assets/recordings/slow.gif" alt="A terminal where the command can't see how slow in_stock is, and lists can_pack as unclear. With the option --slow in_stock, can_pack is worth a look">

Use `--json` to pass the findings to another tool. It prints one object with the counts and every finding, also the groups that the report only counts. File paths and pieces of your source code are part of it. The format follows the same rules as [the other results](data.md).

```bash
python -m anyall find src --json > findings.json
```

| Key | Meaning |
| --- | --- |
| `kind` | always `findings` |
| `counts` | number of findings per verdict |
| `findings` | one object per place: `path`, `line`, `where`, `shape`, `verdict`, `reason`, `checks` and `notes` |
| `findings[].verdict` | `look`, `unclear`, `leave` or `test` |
| `findings[].checks` | the `code` of each check, its guessed `speed` (`cheap`, `unclear`, `slow`, or `null` for asserts) and the `reason` |
| `findings[].notes` | a `kind`, such as `await` or `several_inputs`, and a `text` for people |
| `unread` | `path` and `error` of each file that could not be read |

The notes in the report point to what needs care when you move the checks. They are explained below.

!!! note "What to expect"
    On six published packages (datatrove, django-oscar, Label Studio, MLflow, Open WebUI and Wagtail) the command listed 143 places as worth a look and 5,036 to leave as they are. Four of the six had nothing worth a look. Of the 143 places, 133 were in Open WebUI, and most of those use `await`.

## Move them in five steps

### 1. Turn each condition into a function

Give every check a name and one input. An early return says when to reject, and a check says when to accept, so turn the condition around: `if not order["paid"]: return False` becomes a check that returns `order["paid"]`.

### 2. Keep the order you have

```python
--8<-- "tests/usage/test_migrating.py:after"
```

Use `any` instead of `all` if one passing check is enough. If a check only works once another has passed, say so with [`after`](profile.md#checks-that-rely-on-each-other). The report marks these with "may rely on a check before it".

### 3. Test that the answers are the same

Keep the old function for a while and compare the two on sample inputs:

```python
--8<-- "tests/usage/test_migrating.py:same"
```

### 4. Profile, then change the order

[Profile](profile.md) the checks on inputs that look like production, and copy the suggested order. Use a [plan](plans.md) for paid checks. Do this in a separate change, so that it is easy to undo. If the speed of your checks changes over time, consider [self-tuning](self-tuning.md).

Profiling runs every check on every sample, so first make sure that no check changes anything.

### 5. Confirm the saving

Use [`compare`](profile.md#confirm-the-saving) on other inputs. If the saving is too small to matter, go back to the old code.

You can also put your original conditions in the order you found, and drop `checks` again. Then you only used this package to measure, and your code does not need it when it runs.

## Common cases

### A list that is built first

`all([...])` runs every check before `all` sees the first result. Here moving helps even without a better order.

```python
--8<-- "tests/usage/test_migrating.py:list"
```

### Checks with several inputs

A check takes one input. Put the values that belong together in one object, as in [Use several inputs](patterns.md#use-several-inputs).

### Checks that use await

Use `aio.checks` and `aio.all` instead of `checks` and `all`. The checks still run one by one, in the order you wrote:

```python
--8<-- "tests/usage/test_migrating.py:async"
```

After that, [a plan](async.md#let-a-plan-choose) can suggest which checks to run together. Before you use `aio.together`, make sure that the checks do not share one database connection or session, because many database libraries allow only one query at a time on each.

### A different message or error for each check

The report says "the exits differ". Keep the messages next to the checks, as in [Show a message for each problem](patterns.md#show-a-message-for-each-problem). A new order changes which message comes first.

### A value that later code needs

Often the first check loads something, such as a row from a database, and the rest of the function uses it. Load it before the checks and pass it in as part of the input. If every other check needs that row, the order is fixed and there is nothing to gain.

### Asserts in a test

Collect the checks once and show all of them when the test fails, as in [Show every failure in a test](patterns.md#show-every-failure-in-a-test).

## Leave these as they are

- **Cheap conditions**, such as `x is not None and x.size > 3`.
- **A slow check that already runs last**, unless you want the explanation.
- **Fallback values**, such as `name = given or default`. They pick a value and are not checks.
- **Checks that change something**, such as `save()`. Their order is part of what the code does. The report says "may change something".
- **Checks that edit their input.** The next check then sees something else, so another order can [give another answer](profile.md#checks-that-change-their-input). The report says "edits its input" if it can see this in your code.
- **One check over many items**, such as `all(is_valid(item) for item in items)`. The order of the items matters there, not the order of the checks.
