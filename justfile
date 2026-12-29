# Every command for working on this package. You, the git hooks and CI run the same recipes.

default: check

# The fast checks.
check: lint typecheck test

# Everything that CI runs.
ci: lint typecheck coverage docs workflows package

lint:
    uv run ruff check .
    uv run ruff format --check .

# Let ruff fix what it can.
fix:
    uv run ruff check --fix .
    uv run ruff format .

typecheck:
    uv run ty check

test *args:
    uv run pytest {{ args }}

# The tests again, but fail if they run too little of the code. pyproject.toml has the limit.
coverage:
    uv run pytest --cov

# Test against the oldest dependency versions that pyproject.toml allows.
test-oldest:
    uv run --isolated --no-project --with-editable . --with 'pytest>=8.3' --with 'hypothesis>=6.100' --resolution lowest-direct pytest

docs:
    uv run zensical build --clean --strict

serve-docs:
    uv run zensical serve

# Check the workflows for mistakes and security problems.
workflows:
    uvx --from actionlint-py@1.7.12.25 actionlint
    uvx zizmor@1.33.1 --offline .github/workflows

# Build the package, check how PyPI will show it, then import it in an environment without the source.
package:
    rm -rf dist
    uv build
    uvx twine@7.0.0 check --strict dist/*
    uv run --isolated --no-project --with dist/*.whl python -c "import anyall"

# Set the version and date the changelog, such as `just release 0.1.0`. Publishes nothing.
release version:
    uv run python scripts/release.py cut {{ version }}
    uv version {{ version }}

# Print what the changelog says about a version.
notes version:
    @uv run python scripts/release.py notes {{ version }}

# Check that a tag is on main, and matches the version, the changelog and the repository.
tagged tag:
    uv run python scripts/release.py check {{ tag }}
