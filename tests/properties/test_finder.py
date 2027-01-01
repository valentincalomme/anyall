"""The finder reads code that others wrote, so nothing in it may be a surprise."""

import json
import sysconfig
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from anyall._find import find

CALLS = st.sampled_from(["a(x)", "x.b", "requests.get(x)", "await c(x)", "len(x) > 3", "d"])
CONDITIONS = st.recursive(
    CALLS,
    lambda inner: st.one_of(
        st.tuples(inner, st.sampled_from(["and", "or"]), inner).map(
            "({0[0]} {0[1]} {0[2]})".format
        ),
        inner.map("(not {})".format),
        inner.map("all([{0}, {0}])".format),
        inner.map("any(rule(x) for rule in {})".format),
    ),
    max_leaves=8,
)
SHAPES = st.sampled_from(
    [
        "    if {}:\n        return False\n",
        "    if {}:\n        raise ValueError\n",
        "    y = {}\n",
        "    assert {}\n",
        "    return {}\n",
    ]
)
STATEMENTS = st.tuples(SHAPES, CONDITIONS).map(lambda made: made[0].format(made[1]))

# The directory stays the same for all examples, and each one overwrites the file before it.
same_directory = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


@same_directory
@given(statements=st.lists(STATEMENTS, min_size=1, max_size=6), slow=st.sampled_from(["", "a"]))
def test_reads_any_conditions(tmp_path: Path, statements: list[str], slow: str) -> None:
    """Whatever the conditions look like, the findings are complete and can be stored."""
    file = tmp_path / "code.py"
    file.write_text("async def is_good(x):\n" + "".join(statements), encoding="utf-8")
    found = find([file], [slow])
    assert found.unread == {}
    assert json.loads(found.json()) == found.dict()
    lines = [finding.line for finding in found.items]
    assert lines == sorted(lines), "the findings are not in the order of the file"


@same_directory
@given(st.binary())
def test_survives_files_that_are_not_python(tmp_path: Path, content: bytes) -> None:
    """One broken file must not hide what the others have."""
    broken, code = tmp_path / "broken.py", tmp_path / "code.py"
    broken.write_bytes(content)
    code.write_text("ok = is_a(x) and is_b(x)", encoding="utf-8")
    found = find([broken, code])
    assert set(found.unread) <= {broken}
    assert code in {finding.path for finding in found.items}


@pytest.mark.parametrize("package", ["asyncio", "email", "json", "unittest"])
def test_reads_the_standard_library(package: str) -> None:
    """Real code has more in it than anyone would make up."""
    found = find([Path(sysconfig.get_path("stdlib"), package)])
    assert found.unread == {}
    assert found.items, "nothing was found in code with many conditions"
    assert str(found)
