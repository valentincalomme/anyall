# Common patterns

Short solutions that you can copy. Every example on this page is run by the tests of the package. Where an example uses `valid` without defining it, that stands for your own checks, as in [Get started](../start/index.md#define-your-checks).

## Show a message for each problem

Keep the messages next to the checks, with the name of the check as the key:

```python
--8<-- "tests/usage/test_patterns.py:messages"
```

`first` stops at the first failure. `problems` runs every check, so it can take longer.

With `first`, another order of the checks can change which message people see. Be careful with access checks: if "not found" and "not allowed" change places, someone may learn that a page exists.

## Use several inputs

A check takes one input. Put the values that belong together in one object:

```python
--8<-- "tests/usage/test_patterns.py:inputs"
```

## Accept one of several conditions

Use `some` inside `checks`. In an explanation you then see both the group and its parts.

```python
--8<-- "tests/usage/test_patterns.py:nested"
```

If all your checks are alternatives, you do not need `some`. Pass them to `any` instead of `all`.

A plain `or` inside a check works too. Then the package sees one check, and cannot show or reorder its parts.

## Give a check a setting

Write a function that makes the check. Set its name, so that reports show which one it is:

```python
--8<-- "tests/usage/test_patterns.py:setting"
```

Existing functions, such as `str.strip`, also work as checks. An empty text counts as `False`.

## Filter a list

```python
--8<-- "tests/usage/test_patterns.py:filter"
```

To see why the others were left out, count the checks that failed:

```python
--8<-- "tests/usage/test_patterns.py:count"
```

## Decide first, explain later

Speed comes from stopping early, and a full explanation needs every result. You do not have to choose up front. Keep the results in a variable:

```python
--8<-- "tests/usage/test_patterns.py:later"
```

No check runs twice, so this never costs more than an explanation from the start.

## Log why something was rejected

```python
--8<-- "tests/usage/test_patterns.py:log"
```

The log does not contain the input itself. See [what is left out](data.md#what-is-left-out).

## Show every failure in a test

With several asserts in a row, a test stops at the first one. Use an explanation as the message to see all of them:

```python
--8<-- "tests/usage/test_patterns.py:assert"
```

This suits questions with a yes or no, where the name says enough. For comparisons such as `assert total == 3`, the [`subtests`](https://docs.pytest.org/en/stable/how-to/subtests.html) of pytest 9 are a better choice. They also go on after a failure, and show both values. An explanation only shows that the check failed.

## Count an error as a failure

If a check raises an error, `all` and `any` raise it too. The answer would be a guess without that result. If you do want to treat an error as a failed check, say so for each check:

```python
--8<-- "tests/usage/test_patterns.py:errors"
```

The error counts as an ordinary failure from then on, so the explanation no longer shows it as an error.

## Keep checks free of side effects

A check should only look. If it saves something, sends something or edits its input, another order or an explanation can change what your code does. Do such steps after `all` has given its answer. See [Checks that change their input](profile.md#checks-that-change-their-input) for a real example.

## Share work between checks

Several checks may need the same value, such as a parsed text. Put it on the input, so that the first check that needs it does the work:

```python
--8<-- "tests/usage/test_patterns.py:shared"
```

The first check now takes longer than the others, whichever it is. A profile cannot predict that well, so [compare](profile.md#confirm-the-saving) before you change the order.
