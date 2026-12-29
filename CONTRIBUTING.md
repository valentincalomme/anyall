# Working on anyall

## Setup

The tools are declared in `mise.toml`: uv, just and prek. With mise, `mise install` gets them at the right versions. Python comes from uv.

```sh
uv sync
prek install --prepare-hooks   # git hooks: lint on commit, types and tests on push
just                           # lint, types and tests
```

## Commands

Every command is a just recipe. The git hooks and CI run the same recipes, so a green `just ci` means a green CI run.

| Recipe | What it does |
| --- | --- |
| `just` / `just check` | ruff, ty and pytest |
| `just ci` | everything CI runs: also the coverage, the docs site, the workflow linters and the package |
| `just fix` | let ruff fix what it can |
| `just test -k plan` | pytest, with any arguments |
| `just coverage` | pytest, and fail if less than 95% of the code runs |
| `just docs` / `just serve-docs` | build or serve the docs site |
| `just release 0.2.0` | set the version and date the changelog, without publishing anything |

## Changelog

If people who use the package will notice your change, add a line under "Unreleased" in `CHANGELOG.md`, in the same pull request. Say what changed for them, not what you did in the code.

Use the headings Added, Changed, Deprecated, Removed and Fixed for the stable parts. Changes to experimental parts go under Experimental. Which parts are stable, and what that promises, is in `docs/stability.md`.

## Releasing

1. On a branch, run `just release 0.2.0`. It sets the version and moves the "Unreleased" changes under it. Merge that branch into `main`.
2. Tag the merge commit and push the tag: `git tag v0.2.0 && git push origin v0.2.0`. Or make a release with that tag on GitHub's [releases page](https://github.com/valentincalomme/anyall/releases/new), which also works from a phone. **This publishes the release.** A version on PyPI can be hidden, but never replaced.
3. The `release` workflow checks that the tag is on `main` and matches the version, the changelog and the repository. It runs CI on every supported Python version, publishes to PyPI, and creates the GitHub release with the text from the changelog.
4. Start the next version on `main`: `uv version 0.3.0.dev0`.

To let people try a version first, release it as `0.2.0rc0`, in the same way. Its changes stay under "Unreleased" until `0.2.0` itself.

To try steps 1 and 3 without publishing, run `just release 0.2.0`, then `just package` and `just notes 0.2.0`, and throw the changes away.

## How publishing is set up

PyPI trusts one workflow: `release.yml` in `valentincalomme/anyall`, with the environment `pypi`. No token is stored anywhere. If the repository or the workflow gets another name, change it on PyPI too, under the project's Publishing settings, and in `pyproject.toml`.

If the environment has a required reviewer, a release waits for their approval before it goes to PyPI.
