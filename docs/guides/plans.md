# Plan paid and slow checks

!!! warning "Experimental"
    `plan` and the `cost` of a check can change in any release. See [Stable and experimental](../stability.md).

A single order treats every input the same. In a plan, the next check depends on the results so far and, where that pays off, on a property of the input such as its length. Use one when checks call a language model, an API or a database.

```python
--8<-- "tests/usage/test_planning.py:plan"
```

`cost` is what one call costs, in any unit. Use `minimise="cost"` to spend as little as possible, or leave it out to minimise time. To make fewer calls to something slow or unreliable, give those checks a cost of 1.

Use a plan like the checks it came from. For checks that give a fixed result, the answer is the same:

```python
--8<-- "tests/usage/test_planning.py:use"
```

Printing a plan shows how often each check runs before and after, and the plan as a Python generator. Paste that into your code to have the change reviewed like any other.

## When a property helps

A property helps when it predicts a different best order. That is the case if a check is much slower for some inputs than for others, such as a model that reads long texts, or if different inputs fail different checks. If run times and results are about the same for all inputs, one good order is enough. See the [measurements](results.md#when-a-split-on-a-property-pays-off).

## Properties are only measured when they pay off

`split` offers properties, it does not force them. A property is measured at the point in the plan where it helps, and only for the inputs that get there. Its own time counts against it.

Many properties would seem useful by chance. That is why half of the samples make the plan and the other half judge it. A plan with properties has to beat the plan without them by at least 5% on that second half. Change this with `gain`.

## Limits

- The search tries every allowed next step, so it suits small groups. When there are too many combinations it stops with an error. Plan smaller groups separately in that case.
- Checks run on every sample while planning. With paid checks, start with a few hundred inputs.
- Checks that can return a different answer each time, such as language models, make the statistics less certain.
