# Python reference

This page describes every public name in `anyall` and `anyall.aio`, and is made from the code. The [commands](commands.md) have their own page. For an introduction, see the [tutorial](../start/tutorial.md).

These words have the same meaning everywhere:

- A **check** is a function that takes one input. Its result counts as passed if it is true in Python. It must not change anything. Signatures call its type `Predicate`.
- **`decide`** is the builtin `all` or `any`, whichever you pass the results to. Its type is `Decide`.
- **`samples`** is a list, or another iterable, of inputs that look like those in production.
- **Times** are in seconds. **Shares**, such as `saving` and `gain`, are from 0 to 1.

Names marked as experimental can change in any release, and the others keep working. [Stable and experimental](../stability.md) explains the difference. Attributes that are not on this page are internal and can change without notice.

Results with the methods `dict` and `json` can be passed on as [data](../guides/data.md). Signatures call the type of that dict `Plain`.

## Define checks

::: anyall.checks

::: anyall.Checks
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^formula$"
        - "!^grouped$"

::: anyall.Results

::: anyall.Explanation

::: anyall.check

::: anyall.some

::: anyall.every

::: anyall.Group
    options:
      filters:
        - "!^_"
        - "!^decisive$"

## Measure

::: anyall.profile

::: anyall.Profile
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^recording$"

::: anyall.CheckStats

::: anyall.Relation

::: anyall.Outcome

::: anyall.compare

::: anyall.Comparison

## Plan

Plans are *[experimental](../stability.md)*.

::: anyall.plan

::: anyall.Plan
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^formula$"
        - "!^group$"
        - "!^tree$"

::: anyall.Usage
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^data$"

## Self-tune

Self-tuning is *[experimental](../stability.md)*. See [Self-tuning](../guides/self-tuning.md) for how it decides and what it costs.

::: anyall.tune

::: anyall.TunedChecks
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^checks$"
        - "!^decisive$"
        - "!^learn$"
        - "!^minimise$"
        - "!^needs$"
        - "!^order$"
        - "!^random$"

::: anyall.TuningInfo

## Async checks

Everything in the module `aio` is *[experimental](../stability.md)*. Use it as `from anyall import aio`, because its own `all` and `any` would hide the builtins. See [Fan out or wait](../guides/async.md).

::: anyall.aio.checks

::: anyall.aio.together

::: anyall.aio.Checks
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^needs$"

::: anyall.aio.Results
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^decide$"

::: anyall.aio.all

::: anyall.aio.any

::: anyall.aio.plan

::: anyall.aio.Plan

::: anyall.aio.Option
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^data$"

::: anyall.aio.tune

::: anyall.aio.TunedChecks
    options:
      filters:
        - "!^_"
        - "!^kind$"
        - "!^learn$"
        - "!^random$"
        - "!^running$"
        - "!^timed$"
        - "!^trial$"
        - "!^way$"
        - "!^ways$"

::: anyall.aio.TuningInfo

::: anyall.aio.compare

## Logging

Self-tuning logs every change to the `anyall` logger, at level `INFO`.
