# predicate-profiler

Find the fastest order for the checks in an `any`/`all`.

`all` and `any` stop early, but run checks in the order you wrote them. This package measures your checks on sample inputs and suggests the order that settles the answer soonest. It never changes the order by itself.

This is a prototype, and the name is a placeholder. Start with [docs/index.md](docs/index.md), or see the [measured results](docs/results.md).

## Work on it

Run `just check` for the fast checks, `just ci` for everything CI runs, and `just serve-docs` to read the docs with their examples filled in.
