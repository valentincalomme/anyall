# predicate-profiler

Explain your checks, and find the cheapest way to run them.

`all` and `any` stop early, but run checks in the order you wrote them. They also do not say which checks failed. This package shows every check that failed, measures how checks relate, and plans which one to run next so that slow or paid checks run less often. You keep using `all` and `any`: `all(order_checks(order))`.

This is a prototype, and the name is a placeholder. Start with [docs/index.md](docs/index.md), or see the [measured results](docs/results.md).

To find checks in your own code that may be worth moving, run `python -m predicate_profiler find src`. It only reads the code. [docs/migrate.md](docs/migrate.md) explains the rest.

## Work on it

Run `just check` for the fast checks, `just ci` for everything CI runs, and `just serve-docs` to read the docs with their examples filled in.
