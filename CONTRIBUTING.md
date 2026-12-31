# How to help

Thank you for helping! [mise](https://mise.jdx.dev/getting-started.html) installs the tools with the versions that CI uses:

```sh
mise trust && mise install   # or install uv and just yourself
just install                 # sets up .venv and the git hooks
just check                   # runs the linters, type checker and tests
```

`just` lists all commands. CI and the git hooks call the same ones. These are the ones you need most:

| Command | What it does |
| --- | --- |
| `just check` | Runs the linters, type checker and tests |
| `just fix` | Fixes what the linters can fix, and formats the files |
| `just test -k plan` | Runs some of the tests |
| `just test-on 3.11` | Runs the tests on another Python version, in an environment of its own |
| `just serve-docs` | Shows the documentation while you work on it |
| `just ci` | Runs what CI runs, except for the other systems and Python versions |

Each tool has its settings in a file in `.config`. `pyproject.toml` only describes the package.

- [Commits and pull requests](docs/contributing/pull-requests.md) has the format for titles, commits and the changelog.
- [Release a version](docs/contributing/releasing.md) is for the maintainer.
