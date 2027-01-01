# anyall

<img src="https://valentincalomme.github.io/anyall/assets/logo.png" alt="Logo of anyall: a clipboard with a list of checks, where arrows move one to the top" width="180">

[![PyPI](https://img.shields.io/pypi/v/anyall)](https://pypi.org/project/anyall/)
[![Python versions](https://img.shields.io/pypi/pyversions/anyall)](https://pypi.org/project/anyall/)
[![Status](https://img.shields.io/pypi/status/anyall)](https://pypi.org/project/anyall/)
[![Downloads per month](https://img.shields.io/pypi/dm/anyall)](https://pypistats.org/packages/anyall)
[![License: MIT](https://img.shields.io/github/license/valentincalomme/anyall)](https://github.com/valentincalomme/anyall/blob/main/LICENSE)
[![Slimify](https://img.shields.io/endpoint?url=https%3A%2F%2Fvalentincalomme.github.io%2Fanyall%2Fbadge.json)](https://github.com/valentincalomme/slimify)

[![CI](https://github.com/valentincalomme/anyall/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/valentincalomme/anyall/actions/workflows/ci.yml)
[![Test coverage](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fvalentincalomme%2Fanyall%2Fmain%2F.config%2Fcoverage.toml&query=%24.report.fail_under&prefix=%E2%89%A5%20&suffix=%25&label=coverage&color=brightgreen)](https://valentincalomme.github.io/anyall/dev/contributing/#write-tests)
[![ty](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ty/main/assets/badge/v0.json)](https://github.com/astral-sh/ty)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Docs: Zensical](https://img.shields.io/badge/docs-Zensical-FFA656?logo=zensical)](https://valentincalomme.github.io/anyall/)

**Explain, measure and order the checks in `all` and `any`.** A hobby project, built to see if it could be built.

Python runs the checks in `all` and `any` one by one, and stops as soon as the answer is known. Not everyone who writes Python knows this. It means that the order can matter: a quick check that often fails is better placed before a slow one that rarely does.

If you know which check that is, write it first and you are done. You don't need a package for that. This project started from the next question: could the code find a good order by itself, from statistics it collects while it runs?

## Install

You need Python 3.11 or later. anyall has no dependencies.

```bash
uv add anyall
```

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
- **Async** (experimental): run checks that wait for a database or an API one by one or together.
- **Plan** (experimental): choose the next check from earlier results and properties of the input, or find out which async checks to run together.
- **Self-tune** (experimental): keep measuring while the code runs, and change the order when another one is faster. This is a [multi-armed bandit](https://valentincalomme.github.io/anyall/guides/how-it-works/#self-tuning-as-a-multi-armed-bandit) problem.
- **Find** (experimental): `python -m anyall find src` lists conditions in your own code where the order may matter. It only reads the code.
- **Coding agents:** `python -m anyall skill` tells them how to use anyall, and when plain Python is better.

Every result can be printed, or passed on as [data or JSON](https://valentincalomme.github.io/anyall/guides/data/).

## What to expect

This is not meant to give large speed-ups in production. The order of checks is usually far down the list of things to optimise. First ask whether you need the check at all, and whether the check itself can be faster.

In the [measurements](https://valentincalomme.github.io/anyall/guides/results/), another order sometimes saved a lot and often saved nothing. The package also adds a few microseconds per input, so very quick checks get slower.

Experimental parts can change in any release. The rest is meant to stay as it is from version 0.1.0. [Stable and experimental](https://valentincalomme.github.io/anyall/stability/) explains the difference.

## Documentation

- [Get started](https://valentincalomme.github.io/anyall/start/) in five minutes, or follow the [tutorial](https://valentincalomme.github.io/anyall/start/tutorial/).
- [Guides](https://valentincalomme.github.io/anyall/guides/) for one subject each, such as [common patterns](https://valentincalomme.github.io/anyall/guides/patterns/) or [moving code you already have](https://valentincalomme.github.io/anyall/guides/migrate/).
- [Reference](https://valentincalomme.github.io/anyall/reference/) for every function, attribute and option, and for what is [stable or experimental](https://valentincalomme.github.io/anyall/stability/).

Every example in it is run by the tests.

This describes the last release. What is new on `main` is in the [documentation of the version in development](https://valentincalomme.github.io/anyall/dev/).

## Contributing

[How to help](https://valentincalomme.github.io/anyall/dev/contributing/) explains how to report a problem or change something. Report vulnerabilities [in private](https://github.com/valentincalomme/anyall/security/policy).

## License

[MIT](https://github.com/valentincalomme/anyall/blob/main/LICENSE)
