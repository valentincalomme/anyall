# Every command for working on this package. You, the git hooks and CI run the same recipes.

default: check

# The fast checks.
check: lint typecheck test

# Everything that CI runs.
ci: check docs workflows package

lint:
    uv run ruff check .
    uv run ruff format --check .

# Let ruff fix what it can.
fix:
    uv run ruff check --fix .
    uv run ruff format .

typecheck:
    uv run mypy

test *args:
    uv run pytest {{ args }}

# Test against the oldest dependency versions that pyproject.toml allows.
test-oldest:
    uv run --isolated --no-project --with . --with 'pytest>=8.3' --with 'hypothesis>=6.100' --resolution lowest-direct pytest

docs:
    uv run zensical build --clean --strict

serve-docs:
    uv run zensical serve

# Check the workflows for mistakes and security problems.
workflows:
    uvx --from actionlint-py@1.7.12.25 actionlint
    uvx zizmor@1.33.1 --offline .github/workflows

# Build the package, then import it in an environment without the source.
package:
    rm -rf dist
    uv build
    uv run --isolated --no-project --with dist/*.whl python -c "import predicate_profiler"
