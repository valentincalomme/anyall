# predicate-profiler

Write faster and cheaper checks for your own use case.

You use `all` and `any` every day to validate, filter and guard. The best way to run those checks depends on your data: how often each one fails, how long it takes, and what it costs to call. This package measures that and tells you what to change.

- **Keep `all` and `any`.** `all(order_checks(order))` gives the same answer as before.
- **See every check that failed**, not only the first.
- **Get a better order**, or a plan that depends on earlier results and on the input.
- **Follow changes.** As an option, checks can keep measuring themselves and change their own order.
- **Fan out or wait.** For async checks, find out which calls to make together.

You stay in control: unless you turn on self-tuning, it only suggests a change to your code, and you review it like any other.

This is a prototype, and the name is a placeholder. Start with [docs/index.md](docs/index.md), or see the [measured results](docs/results.md).

To find conditions in your own code where the order may matter, run `python -m predicate_profiler find src`. It only reads the code. [docs/migrate.md](docs/migrate.md) explains the rest.

## Work on it

Run `just check` for the fast checks, `just ci` for everything CI runs, and `just serve-docs` to read the docs with their examples filled in.
