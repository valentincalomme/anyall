"""Tests for guessing from the code whether a check is slow."""

from pathlib import Path

import pytest

from anyall._find import find
from anyall._speed import Guess, Speed

IMPORTS = "import hmac\nimport requests\nfrom flask import session as cookies\n"


def guess(folder: Path, check: str, setup: str = "") -> Guess:
    """What to expect of a check. The finder only looks at two or more, so it gets another."""
    file = folder / "code.py"
    code = f"{IMPORTS}{setup}\nasync def f(x):\n    if {check} and other(x): pass\n"
    file.write_text(code, encoding="utf-8")
    found = find([file])
    assert found.unread == {}
    return found.items[-1].parts[0].guess


class TestCalls:
    """The name of what is called says most."""

    @pytest.mark.parametrize(
        ("check", "reason"),
        [
            pytest.param("requests.get(x)", "network, requests.get", id="a module for networks"),
            pytest.param("await requests.get(x)", "network, requests.get", id="with await"),
            pytest.param("await ready(x)", "await ready(x)", id="await says it by itself"),
            pytest.param("cursor.execute(x)", "database, cursor.execute", id="a method"),
            pytest.param(
                "User.objects.filter(x)", "database, User.objects.filter", id="a Django query"
            ),
            pytest.param(
                "x.db_session.get(x)", "network or database, x.db_session.get", id="a session"
            ),
            pytest.param(
                "db_connection.send(x)", "database, db_connection.send", id="a connection"
            ),
        ],
    )
    def test_that_are_slow(self, tmp_path: Path, check: str, reason: str) -> None:
        """These leave the computer, so they take a thousand times longer than other calls."""
        assert guess(tmp_path, check) == Guess(Speed.SLOW, reason)

    @pytest.mark.parametrize(
        "check",
        [
            pytest.param("len(x)", id="a builtin"),
            pytest.param("x.startswith('a')", id="a method of text"),
            pytest.param("hmac.compare_digest(x, x)", id="a module that only calculates"),
            pytest.param("x.request.session.get('user')", id="a session in a cookie"),
            pytest.param("cookies.get('user')", id="the session of Flask"),
            pytest.param("db_conn.get('host')", id="a dictionary about a connection"),
        ],
    )
    def test_that_are_cheap(self, tmp_path: Path, check: str) -> None:
        """Some of these look like calls to a service, and only read what is there."""
        assert guess(tmp_path, check).speed is Speed.CHEAP

    @pytest.mark.parametrize(
        ("check", "reason"),
        [
            pytest.param("open(x)", "uses files, open", id="open"),
            pytest.param("x.path.exists()", "uses files, x.path.exists", id="a path"),
            pytest.param("[y for y in x]", "loops over data", id="a loop"),
            pytest.param("make(x)(x)", "can't see inside make(x)", id="what a function returns"),
            pytest.param("x.cache.get(x)", "can't see inside x.cache.get", id="a cache"),
        ],
    )
    def test_that_depend_on_the_data(self, tmp_path: Path, check: str, reason: str) -> None:
        """The reason says what was seen, so that you can judge it yourself."""
        found = guess(tmp_path, check)
        assert (found.speed, found.reason) == (Speed.UNCLEAR, reason)


class TestDefinitions:
    """What is defined in the file is looked up there."""

    def test_only_what_runs_counts(self, tmp_path: Path) -> None:
        """A function that is only defined inside another one takes no time."""
        setup = """
def quick(x):
    def later():
        return requests.get(x)
    return x
"""
        assert guess(tmp_path, "quick(x)", setup).speed is Speed.CHEAP

    def test_other_statements_are_skipped(self, tmp_path: Path) -> None:
        """Only a name can stand for a list of checks, and only a method for a function."""
        setup = (
            "x.rules = [1]\nclass Shop:\n    size = 3\n    def ask(self): return requests.get(1)\n"
        )
        assert guess(tmp_path, "Shop.ask(x)", setup).speed is Speed.SLOW
