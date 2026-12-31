# Use results as data

Every result is an object with typed attributes. You can print it, or pass it on as data:

- `print(result)` gives the version for people
- `result.dict()` gives plain Python data: dicts, lists, strings, numbers, booleans and `None`
- `result.json()` gives the same as JSON

This works for the results of `explain`, `profile`, `plan`, `compare`, `aio.plan`, `aio.compare` and the `info()` of self-tuning, also for async checks.

```python
--8<-- "tests/usage/test_results_as_data.py:explain"
```

The JSON looks like this:

```json
{
  "kind": "explanation",
  "name": "order_checks",
  "failed": ["in_stock"],
  "checks": [
    {"name": "has_lines", "status": "passed", "error": null, "checks": []},
    {"name": "in_stock", "status": "failed", "error": null, "checks": []}
  ]
}
```

## Analyse a profile

`checks` and `outcomes` are lists with one object per row, so they fit in a data frame. `outcomes` holds every combination of results that was seen, with the number of inputs and the time per check. From that you can work out any conditional statistic, or the time of any order.

```python
--8<-- "tests/usage/test_results_as_data.py:analyse"
```

## What to expect

- `kind` says which result it is.
- Times are in seconds, including `before`, `after`, `mean`, `rank`, `predicted` and `measured`. Shares, such as `saving`, are from 0 to 1.
- A check has the status `passed`, `failed`, `error` or `skipped`.
- Lists such as `results` and `seconds` in an outcome, and `runs` in a plan, follow the order of `checks`.
- A number that does not exist is `null`, for example the time per settled input of a check that never fails.

## What is left out

- **Inputs** are never included.
- **Errors** are given by type only, because a message can quote the input. To include messages, use `json(messages=True)` on an explanation. The printed version always shows them.
- **The checks themselves** appear by name. So JSON cannot be turned back into checks. Give each check its own name, because two checks with the same name look alike.

There is one thing to look out for. A plan that splits on a property contains the value it splits on, and that value comes from your sample. Leave out properties that hold personal data.
