# How to help

This part of the documentation is for people who want to change anyall. You don't need it to use anyall.

Read it in the [documentation of the version in development](https://valentincalomme.github.io/anyall/dev/contributing/), because the one of the last release can be behind `main`.

## Report a problem or suggest something

[Open an issue](https://github.com/valentincalomme/anyall/issues/new). For a problem, add a few lines of code that show it, what you expected, and the version of anyall. Have you used anyall in real code? Then say what it gained, also if that was nothing. That decides which [experimental parts](../stability.md) become stable.

For something that puts people at risk, follow the [security policy](https://github.com/valentincalomme/anyall/security/policy) instead.

## Set up the project

You need [uv](https://docs.astral.sh/uv/) and [just](https://just.systems). [mise](https://mise.jdx.dev/getting-started.html) installs both, with the versions that CI uses:

```bash
mise trust && mise install
just install   # sets up .venv and the git hooks
just check     # runs the linters, type checker and tests
```

`just` lists all commands. CI and the git hooks call the same ones. These are the ones you need most:

| Command | What it does |
| --- | --- |
| `just check` | Runs the linters, type checker and tests |
| `just fix` | Fixes what the linters can fix, and formats the files |
| `just test -k plan` | Runs some of the tests |
| `just test-on 3.11` | Runs the tests on another Python version, in an environment of its own |
| `just explore` | Runs the property tests with thousands of new examples |
| `just serve-docs` | Shows this site while you work on it |
| `just record` | Records the terminal for the guides |
| `just links` | Finds dead links, also on other sites. This runs every week, and not on each pull request |
| `just ci` | Runs what CI runs, except for the other systems and Python versions |

## Find your way

Users import everything from `anyall` and `anyall.aio`. The other modules start with an underscore, so they can change at any time:

| Place | What is there |
| --- | --- |
| `_checks.py` | `check`, `some` and `every`. Together with `_results.py`, this is what runs in production, so it has to stay fast |
| `_results.py` | `checks`, the results for one input, and the explanation |
| `_formula.py` | The checks and groups as a formula, for everything that has to reason about them |
| `_profile.py` | Records every check on every sample, and finds the best order |
| `_plan.py`, `_tree.py` | Finds a plan, and writes it as Python |
| `_tuning.py` | Self-tuning |
| `_aio.py`, `_aioplan.py`, `_aiotuning.py` | The same for async checks |
| `_find.py`, `_speed.py` | The command that reads your code, and its guesses about speed |
| `_data.py`, `_report.py` | How results become data, and text |

`benchmarks` has the scripts behind the [results](../guides/results.md). They need `uv sync --group bench`, and some need a database or a download. Each script writes what it measured to `benchmarks/results.json`, and every page takes its numbers from that file. So run a script again to update the pages. Then read them, because the sentences around the numbers don't change by themselves.

## Write tests

- Name a test after what anyall should do, so that a failure explains itself. Its docstring says why that matters.
- The ordinary tests cover every line and branch. If a test can't reach a line, remove the line.
- Every test runs on the fake clock of `tests/clock.py`. `time.sleep` and `asyncio.sleep` move it forward at once, so a test about slow checks is still fast, and gives the same result on a busy machine.
- Another order must never give another answer. If you change how an order is chosen, `tests/properties` tries it on random checks and inputs.
- A bug gets a test that fails because of it, before the fix.

## Write documentation

- Examples come from `tests/usage`, so that they always work. Add a new one there between `[start:name]` and `[end:name]`, and include it in the page. A page has no Python code of its own.
- What an example prints is compared with the page in `tests/test_printed.py`. Measured numbers can differ, because the tests use the fake clock.
- The text in the [Python reference](../reference/python.md) comes from the docstrings in `src/anyall`. The page itself lists the names, and which of their attributes are internal. Explain every argument under `Args:`, and every attribute in a text below it.
- The options in [Commands](../reference/commands.md) come from `src/anyall/__main__.py`. To change a text there, change the help of the option.
- A recording of the terminal is a script in `docs/recordings`. See [Record the terminal](#record-the-terminal).
- The README is also shown on GitHub and PyPI, which can't include files. It holds a copy of an example, and a test fails when that differs.
- Say what a feature costs, and when it doesn't help. Numbers come from a script in `benchmarks`.

Tests also fail when a public name, argument, attribute, command or error message isn't documented, when no page shows an example, and when a page isn't in the navigation.

### Record the terminal

[VHS](https://github.com/charmbracelet/vhs) types the commands in `docs/recordings` and records what they really print. The recordings are not in the repository. The `deploy-docs` workflow makes them when the site is published, and makes them again only after a change in the scripts, the code or the tools. If a command doesn't print what its script waits for, nothing is published.

To see them on your computer, run `just docs` and then `just record`, and open `site/index.html`. Without `just record`, the pages show a description instead. The first time, [mise](https://mise.jdx.dev) downloads VHS, ffmpeg and the font, about 70 MB. On macOS and Windows, VHS only finds fonts that are installed on the system, so install [JetBrains Mono](https://www.jetbrains.com/lp/mono/) yourself there.

When a pull request changes a script or the command line, the `record` workflow makes a preview, which you find under "Artifacts" in its run.

To add a recording, copy a script, change its `Output`, and show it in a guide with the same `<img>` as the others, because the build refuses a Markdown image that doesn't exist yet. Describe in `alt` what happens in it, for people who can't see it. Keep text that people copy on the page itself.

### What gets published

The site has the documentation of two versions:

| Address | Version |
| --- | --- |
| [`/anyall/`](https://valentincalomme.github.io/anyall/) | The last release. Trial versions only count until there is a final one |
| [`/anyall/dev/`](https://valentincalomme.github.io/anyall/dev/) | `main`, with a banner that says so |

The `deploy-docs` workflow builds both, at each push to `main` and after each release. So a change shows up in `dev` at once, and at the main address when it is released. That also goes for a correction in the text. If one can't wait, release a new version.

A page that is new on `main` already has its later address too, with the same banner. This way, a link to it works before the release. No page of the last release links to it.

Link to the main address, except in texts for contributors, such as `CONTRIBUTING.md`. They work on `main`, so they need `dev`.

To see the banner, run `MIKE_DOCS_VERSION=dev just docs` and open `site/index.html`. The banner is in `.config/theme/main.html`. A pull request that changes the workflow also builds the whole site, which you find under "Artifacts" in its run.

## Open a pull request

[Commits and pull requests](pull-requests.md) has the format for titles, commits and the changelog. Read the [design decisions](decisions.md) first if you change how anyall behaves.
