# anyall

[![PyPI](https://img.shields.io/pypi/v/anyall)](https://pypi.org/project/anyall/)
[![Python versions](https://img.shields.io/pypi/pyversions/anyall)](https://pypi.org/project/anyall/)
[![Status](https://img.shields.io/pypi/status/anyall)](https://pypi.org/project/anyall/)
[![Downloads per month](https://img.shields.io/pypi/dm/anyall)](https://pypistats.org/packages/anyall)
[![License: MIT](https://img.shields.io/github/license/valentincalomme/anyall)](https://github.com/valentincalomme/anyall/blob/main/LICENSE)

[![CI](https://github.com/valentincalomme/anyall/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/valentincalomme/anyall/actions/workflows/ci.yml)
[![Test coverage](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Fanyall%2Fmain%2Fpyproject.toml&query=%24.tool.coverage.report.fail_under&prefix=%E2%89%A5%20&suffix=%25&label=coverage&color=brightgreen)](https://github.com/valentincalomme/anyall/blob/main/CONTRIBUTING.md#commands)
[![ty](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ty/main/assets/badge/v0.json)](https://github.com/astral-sh/ty)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

**Explain, measure and order the checks in `all` and `any`.** A hobby project, built to see if it could be built.

Python runs the checks in `all` and `any` one by one, and stops as soon as the answer is known. Not everyone who writes Python knows this. It means that the order can matter: a quick check that often fails is better placed before a slow one that rarely does.

If you know which check that is, write it first and you are done. You don't need a package for that. This project started from the next question: could the code find a good order by itself, from statistics it collects while it runs?

## Install

```bash
uv add anyall
```

Or `pip install anyall`. It needs Python 3.11 or newer, and has no dependencies.

## Quick start

Put your checks together, and pass the result to `all` or `any`:

```python
from anyall import checks


def has_name(user):
    return user["name"] != ""


def has_email(user):
    return "@" in user["email"]


def is_new(user):
    return user["email"] not in {"ada@example.com"}


valid = checks(has_name, has_email, is_new)
user = {"name": "", "email": "ada@example.com"}

if not all(valid(user)):
    print(valid(user).explain())
```

`all` stops at the first check that fails. `explain()` shows them all:

```text
failed   has_name
passed   has_email
failed   is_new
```

## Features

- **Explain:** show every check that failed, not only the first.
- **Profile:** measure how long each check takes, how often it fails and how the checks relate, and suggest an order.
- **Async:** run checks that wait for a database or an API one by one or together.
- **Plan** (experimental): choose the next check from earlier results and properties of the input, or find out which async checks to run together.
- **Self-tune** (experimental): keep measuring while the code runs, and change the order when another one is faster. This is a [multi-armed bandit](https://github.com/valentincalomme/anyall/blob/main/docs/how-it-works.md#self-tuning-as-a-multi-armed-bandit) problem.
- **Find** (experimental): `python -m anyall find src` lists conditions in your own code where the order may matter. It only reads the code.

Every result can be printed, or passed on as [data or JSON](https://github.com/valentincalomme/anyall/blob/main/docs/data.md).

## What to expect

This is not meant to give large speed-ups in production. The order of checks is usually far down the list of things to optimise. First ask whether you need the check at all, and whether the check itself can be faster.

In the [measurements](https://github.com/valentincalomme/anyall/blob/main/docs/results.md), another order sometimes saved a lot and often saved nothing. The package also adds a few microseconds per input, so very quick checks get slower.

Experimental parts can change in any release. The rest is meant to stay as it is from version 0.1.0. [Stable and experimental](https://github.com/valentincalomme/anyall/blob/main/docs/stability.md) explains the difference.

## Documentation

- [Getting started](https://github.com/valentincalomme/anyall/blob/main/docs/start.md): try it in five minutes
- [Tutorial](https://github.com/valentincalomme/anyall/blob/main/docs/tutorial.md): learn all of it with one example
- [Common patterns](https://github.com/valentincalomme/anyall/blob/main/docs/patterns.md): solve something specific
- [Move to checks](https://github.com/valentincalomme/anyall/blob/main/docs/migrate.md): use it in code you already have
- [Reference](https://github.com/valentincalomme/anyall/blob/main/docs/reference.md): every function and attribute
- [How it works](https://github.com/valentincalomme/anyall/blob/main/docs/how-it-works.md): how it finds an order
- [Changelog](https://github.com/valentincalomme/anyall/blob/main/CHANGELOG.md): what changed in each release

## Contributing

`just check` runs the fast checks, and `just ci` runs everything that CI runs. [CONTRIBUTING.md](https://github.com/valentincalomme/anyall/blob/main/CONTRIBUTING.md) has the rest.

## License

[MIT](https://github.com/valentincalomme/anyall/blob/main/LICENSE)
