# Working on anyall

## Setup

The tools are declared in `mise.toml`: uv, just and prek. With mise, `mise install` gets them at the right versions. Python comes from uv.

```sh
uv sync
prek install     # git hooks: lint on commit, types and tests on push
just             # lint, types and tests
```

## Commands

Every command is a just recipe. The git hooks and CI run the same recipes, so a green `just ci` means a green CI run.

| Recipe | What it does |
| --- | --- |
| `just` / `just check` | ruff, mypy and pytest |
| `just ci` | everything CI runs: also the docs site, the workflow linters and the package |
| `just fix` | let ruff fix what it can |
| `just test -k plan` | pytest, with any arguments |
| `just docs` / `just serve-docs` | build or serve the docs site |
| `just release 0.2.0` | set the version and date the changelog, without publishing anything |

## Changelog

If people who use the package will notice your change, add a line under "Unreleased" in `CHANGELOG.md`, in the same pull request. Say what changed for them, not what you did in the code.

Use the headings Added, Changed, Deprecated, Removed and Fixed for the stable parts. Changes to experimental parts go under Experimental. Which parts are stable, and what that promises, is in `docs/stability.md`.

## Releasing

1. On a branch, run `just release 0.2.0`. It sets the version and moves the "Unreleased" changes under it. Merge that branch into `main`.
2. Tag the merge commit and push the tag: `git tag v0.2.0 && git push origin v0.2.0`. **This publishes the release.** A version on PyPI can be hidden, but never replaced.
3. The `release` workflow checks that the tag is on `main` and matches the version, the changelog and the repository. It runs CI on every supported Python version, publishes to PyPI, and creates the GitHub release with the text from the changelog.
4. Start the next version on `main`: `uv version 0.3.0.dev0`.

To try steps 1 and 3 without publishing, run `just release 0.2.0`, then `just package` and `just notes 0.2.0`, and throw the changes away.

## Before the first release

In this order:

1. Rename the repository to `anyall`. The release stops if the name is not the one in `pyproject.toml`, and PyPI refuses a repository that it knows under another name.
2. Make the repository public. A release puts the source on PyPI and the repository's name in a public log, and the package page links here.
3. In the repository's settings, create an environment `pypi`. Add yourself as a required reviewer, so that nothing goes out until you approve it. On GitHub's Free, Pro and Team plans this only works in a public repository.
4. On PyPI, under [Publishing](https://pypi.org/manage/account/publishing/), add a pending publisher: project `anyall`, owner `valentincalomme`, repository `anyall`, workflow `release.yml`, environment `pypi`. This does not reserve the name. Only the first release does.
5. In `docs/start.md`, replace the note about installing from a copy with `uv add anyall`.
