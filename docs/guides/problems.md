# Problems and solutions

This page has every error that anyall raises itself, with what to do about it. A `…` stands for a part that is different each time, such as the name of a check. An error from one of your own checks is [passed on](patterns.md#count-an-error-as-a-failure), so you see it as it is.

## When you define checks

Most of these are raised as soon as the code that defines the checks runs, so they don't wait for the first input.

| Message | What to do |
| --- | --- |
| `the same check appears twice` | A function can be in `checks` only once, also inside a group. Remove one, or write a second function if you really want it to run twice |
| `… must come after …` | The first check has [`after`](profile.md#checks-that-rely-on-each-other). Put the check that it relies on before it, and not in the same `aio.together` |
| `… would never run: any stops as soon as … passes` | Inside `some`, or with `any`, a check can't rely on another one that passes, because the answer is known by then. Remove `after`, or put both in `every` |
| `… relies on …, which is inside another group` | `after` only works for a check at the same level, or in a group around it. Move the two into the same group, or rely on the whole group |
| `… is async; use aio.checks` | A check with `async def` needs [`aio.checks`](async.md#define-async-checks) |

## When you use them

| Message | What to do |
| --- | --- |
| `pass the results to all() or any() to get one answer` | `if valid(user):` needs `if all(valid(user)):` |
| `pass the results to aio.all() or aio.any() to get one answer` | The same for async checks: `if await aio.all(ready(order)):` |
| `an explanation is not true or false; use all() or any() on the results` | Keep the results in a variable, and [explain them later](patterns.md#decide-first-explain-later) |
| `the first argument must be the builtin all or any` | `profile`, `compare`, `plan` and `tune` start with `all` or `any`, without calling it. For async checks these are the builtins too, not `aio.all` |
| `these checks were tuned for aio.…` | `aio.tune` learned what is best for one of the two. Use that one, or tune the checks again for the other |

## When you measure or plan

| Message | What to do |
| --- | --- |
| `a comparison takes at least two inputs` | Each version gets half of the inputs. A few hundred give a steadier number |
| `a plan takes at least two samples` | Half of the samples make the plan, and half judge it. Start with a few hundred |
| `too many checks or properties to plan; plan smaller groups separately` | Leave out properties in `split`, or make a plan for a part of the checks |
| `this handles up to … checks` | `aio.plan` and `aio.tune` try the combinations of checks, and there are too many. Put checks that belong together in one function |
| `any stops when a check passes, so none can rely on another passing` | `aio.plan` and `aio.tune` got `any` with checks that have `after`. Use `all`, or remove `after` |
| `no way to stay within the limits; the least is … calls and a cost of … per input` | Raise `calls` or `cost` to at least these numbers |

## When you set up self-tuning

| Message | What to do |
| --- | --- |
| `explore must be from 0 to 1` | It is a share, so 2% is `0.02` |
| `window must be at least …` | With fewer explored inputs, the choice would be a guess |
| `minimise must be "time" or "cost"` | There is no other goal |
| `no check has a cost; set one with @check(cost=...), or use "time"` | Say [what a call costs](plans.md) for at least one check |

## When you write instructions for agents

| Message | What to do |
| --- | --- |
| `… was not written by anyall, so nothing was changed` | `python -m anyall skill` found instructions that are your own, or a link to them. Move or remove that file first, or keep it and skip the command |

## It works, but not as you expected

**The suggested order is hardly faster.** That is common. See [when a new order does not help](profile.md#when-a-new-order-does-not-help).

**A profile says that the order saves less than `checks()` itself adds.** Your checks are too quick for the order to matter. Write them with `and` or `or`, and keep `checks` only if you want `explain()`.

**`compare` finds less than `profile` predicted.** The inputs may differ from the sample, or checks share work. See [Confirm the saving](profile.md#confirm-the-saving).

**Another order gives another answer.** A check probably [changes its input](profile.md#checks-that-change-their-input), or doesn't always return the same.

**A report shows `<lambda>` with a file and a line.** A `lambda` has no name of its own, so that is where it was written. Use a named function, or set the name as in [Give a check a setting](patterns.md#give-a-check-a-setting).

**Self-tuning never changes the order.** It needs 50 explored inputs, and an order that is at least 5% faster. `print(tuned.info())` shows how far it is.

Is your problem not here? [Open an issue](https://github.com/valentincalomme/anyall/issues/new).
