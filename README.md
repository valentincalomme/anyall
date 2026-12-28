# anyall

A hobby project about the order of the checks in `all` and `any`.

Python runs the checks in `all` and `any` one by one, and stops as soon as the answer is known. Not everyone who writes Python knows this. It means that the order can matter: a quick check that often fails is better placed before a slow one that rarely does.

If you know which check that is, write it first and you are done. You don't need a package for that. This project started from the next question: could the code find a good order by itself, from statistics it collects while it runs?

## What it does

- **Explain:** show every check that failed, not only the first.
- **Profile:** measure how long each check takes, how often it fails and how the checks relate, and suggest an order.
- **Plan:** choose the next check from earlier results and properties of the input.
- **Fan out or wait:** for async checks, find out which ones to run together.
- **Self-tune:** keep measuring while the code runs, and change the order when another one is faster. This is a [multi-armed bandit](https://github.com/valentincalomme/anyall/blob/main/docs/how-it-works.md#self-tuning-as-a-multi-armed-bandit) problem.

Every result can be printed, or passed on as [data or JSON](https://github.com/valentincalomme/anyall/blob/main/docs/data.md).

The checks stay in `all` and `any`: `all(order_checks(order))`.

## What to expect

This was built to see if it could be built, and to learn about measuring and improving code. It is not meant to give large speed-ups in production.

The order of checks is usually far down the list of things to optimise. First ask whether you need the check at all, and whether the check itself can be faster. In the [measurements](https://github.com/valentincalomme/anyall/blob/main/docs/results.md), another order sometimes saved a lot and often saved nothing. The package also adds a few microseconds per input, so very quick checks get slower.

Plans, self-tuning and the command below are experimental and can change in any release. The rest is meant to stay as it is. [Stable and experimental](https://github.com/valentincalomme/anyall/blob/main/docs/stability.md) explains the difference. Start with [Getting started](https://github.com/valentincalomme/anyall/blob/main/docs/start.md), or go through the [tutorial](https://github.com/valentincalomme/anyall/blob/main/docs/tutorial.md).

To find conditions in your own code where the order may matter, run `python -m anyall find src`. It only reads the code. [docs/migrate.md](https://github.com/valentincalomme/anyall/blob/main/docs/migrate.md) explains the rest.

## Work on it

Run `just check` for the fast checks, `just ci` for everything CI runs, and `just serve-docs` to read the docs with their examples filled in. [CONTRIBUTING.md](https://github.com/valentincalomme/anyall/blob/main/CONTRIBUTING.md) has the rest, and the [changelog](https://github.com/valentincalomme/anyall/blob/main/CHANGELOG.md) says what changed.
