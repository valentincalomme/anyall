"""Tests for finding checks in existing code."""

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from anyall.__main__ import main
from anyall._find import Finding, Verdict, find


def scan(folder: Path, code: str, *slow: str) -> list[Finding]:
    """Find the checks in this code. Nothing may be unreadable."""
    file = folder / "code.py"
    file.write_text(textwrap.dedent(code), encoding="utf-8")
    found = find([file], slow)
    assert not found.unread
    return list(found.items)


def scan_one(folder: Path, code: str, *slow: str) -> Finding:
    """Find the checks in this code, where there should be one place with checks."""
    (finding,) = scan(folder, code, *slow)
    return finding


class TestShapes:
    """Checks are written in many ways, and all of them count."""

    @pytest.mark.parametrize(
        "code",
        [
            "ok = is_a(x) and is_b(x)",
            "ok = [x for x in items if a(x) and b(x)]",
            "def is_good(x):\n    return a(x) and b(x)",
            "def good(x) -> bool:\n    return a(x) or b(x)",
            "ok = all(check(x) for check in [a, b])",
            "RULES = [a, b]\nok = all(rule(x) for rule in RULES)",
        ],
    )
    def test_are_found(self, tmp_path: Path, code: str) -> None:
        """Each of these has two checks, whatever holds them together."""
        assert len(scan_one(tmp_path, code).parts) == 2

    @pytest.mark.parametrize(
        "code",
        [
            "name = given(x) or default(x)",  # a value with a fallback, not a check
            "if a > 1 and b > 2: pass",  # nothing is called
            "ok = all(is_valid(item) for item in items)",  # one check over many items
            "if is_valid(x): pass",  # a single check
            "ok = all(results)",  # no checks to see
            "ok = {'a': 1} and given(x)",  # a value, not a check
            "ok = -given(x) and a(x)",  # a number, not a check
        ],
    )
    def test_are_not_found(self, tmp_path: Path, code: str) -> None:
        """Here, another order would change the meaning, or there is nothing to order."""
        assert scan(tmp_path, code) == []

    def test_early_returns_with_what_they_need(self, tmp_path: Path) -> None:
        """What a check needs moves with it, such as the query before `if not stock`."""
        finding = scan_one(
            tmp_path,
            """
            def can_ship(order, db):
                if order is None or order.cancelled:
                    return False
                stock = db.execute("...")
                if not stock:
                    return False
                return is_paid(order)
            """,
        )
        assert [part.text for part in finding.parts] == [
            "order is None",
            "order.cancelled",
            "not stock",
            "is_paid(order)",
        ]
        assert finding.verdict is Verdict.LOOK
        assert "has 2 inputs to combine: db, order" in [note.text for note in finding.notes]

    def test_filters_in_a_loop(self, tmp_path: Path) -> None:
        """A filter that skips an item is a check too."""
        finding = scan_one(
            tmp_path,
            """
            for page in pages:
                if not client.fetch(page):
                    continue
                if len(page) < 10:
                    continue
                keep(page)
            """,
        )
        assert finding.shape == "early `continue`"
        assert finding.verdict is Verdict.LOOK

    def test_asserts_in_a_row(self, tmp_path: Path) -> None:
        """Two asserts, or a comparison that pytest explains, are not worth it."""
        code = """
            def test_page():
                assert page.title
                assert page.links == 3  # pytest shows both sides of a comparison
                assert has_header(page)
                assert has_footer(page)

            def test_two():
                assert a(1)
                assert b(1)
            """
        finding = scan_one(tmp_path, code)
        assert finding.verdict is Verdict.TEST
        assert len(finding.parts) == 3

    def test_a_new_kind_of_exit_starts_a_new_group(self, tmp_path: Path) -> None:
        """Whoever raises an error means something else than whoever returns."""
        findings = scan(
            tmp_path,
            """
            def ship(order):
                if not known(order):
                    return
                if not paid(order):
                    return
                if not in_stock(order):
                    raise SoldOut
                if not address(order):
                    raise Unknown
            """,
        )
        assert [finding.shape for finding in findings] == ["early `return`", "early `raise`"]


class TestVerdicts:
    """Whether another order may help depends on the speed of each check."""

    @pytest.mark.parametrize(
        ("condition", "verdict"),
        [
            ("requests.get(url).ok and url.startswith('https')", Verdict.LOOK),
            ("url.startswith('https') and requests.get(url).ok", Verdict.LEAVE),
            ("url.startswith('https') and len(url) < 80", Verdict.LEAVE),
            ("known(url) and allowed(url)", Verdict.UNCLEAR),
            ("url and known(url)", Verdict.LEAVE),
            ("(page := requests.get(url)) and page.ok", Verdict.LEAVE),
            ("requests.get(url).ok and db.save(url)", Verdict.LEAVE),
            ("not (requests.get(url).ok or url == 'x')", Verdict.LOOK),
            ("all([url.startswith('https'), requests.get(url).ok])", Verdict.LOOK),
            ("requests.Request(url) and known(url)", Verdict.UNCLEAR),
        ],
    )
    def test_follow_from_the_order_and_the_speed(
        self, tmp_path: Path, condition: str, verdict: Verdict
    ) -> None:
        """Only a slow check before a quicker one is worth a look."""
        code = f"import requests\nif {condition}:\n    pass\n"
        assert scan_one(tmp_path, code).verdict is verdict

    def test_stay_open_for_a_list_from_elsewhere(self, tmp_path: Path) -> None:
        """What is in the list is only known when the program runs."""
        finding = scan_one(tmp_path, "def f(x, rules):\n    return all(rule(x) for rule in rules)")
        assert finding.verdict is Verdict.UNCLEAR

    def test_leave_checks_that_need_the_loaded_row(self, tmp_path: Path) -> None:
        """Nothing can be checked about a row before it is loaded."""
        finding = scan_one(
            tmp_path,
            """
            def edit(id, user):
                row = db.get(id)
                if row is None:
                    raise NotFound
                if row.owner != user:
                    raise Forbidden
            """,
        )
        assert finding.verdict is Verdict.LEAVE
        assert finding.reason == "the checks after the slowest one rely on it"
        assert "the exits differ, so the order decides which one is used" in [
            note.text for note in finding.notes
        ]

    @pytest.mark.parametrize(
        ("body", "edits"),
        [
            ("page.text = page.text.strip()", True),
            ("page.words.append(1)", True),
            ("del page['title']", True),
            ("page = dict(page)\n    page['title'] = ''", False),
            ("words = page.split()\n    words.append(1)", False),
        ],
    )
    def test_leave_checks_that_edit_their_input(
        self, tmp_path: Path, body: str, edits: bool
    ) -> None:
        """Moving such a check could change the answer."""
        code = (
            f"def is_clean(page):\n    {body}\n    return known(page)\n\n"
            "if is_clean(page) and page.text:\n    pass\n"
        )
        finding = scan_one(tmp_path, code, "known")
        assert ("edits its input: is_clean" in [note.text for note in finding.notes]) is edits
        assert finding.verdict is (Verdict.LEAVE if edits else Verdict.LOOK)

    def test_take_await_for_slow(self, tmp_path: Path) -> None:
        """Whoever writes await waits for something, such as a network."""
        code = "async def f(x):\n    if await allowed(x) and x.active:\n        pass"
        finding = scan_one(tmp_path, code)
        assert finding.verdict is Verdict.LOOK
        assert "uses await, so it needs `aio.checks`" in [note.text for note in finding.notes]

    @pytest.mark.parametrize(
        "guard",
        ["x is not None", "'key' in x", "isinstance(x, dict)", "len(x) > 3", "not x", "x"],
    )
    def test_leave_checks_behind_a_guard(self, tmp_path: Path, guard: str) -> None:
        """Without the guard, the check after it could raise an error."""
        finding = scan_one(tmp_path, f"if {guard} and known(x): pass")
        assert finding.verdict is Verdict.LEAVE
        assert "`known(x)` may rely on a check before it" in [note.text for note in finding.notes]


class TestSpeed:
    """Whether a check is slow is a guess from what it calls."""

    def test_looks_inside_functions_in_other_files(self, tmp_path: Path) -> None:
        """The reason names the file and the line, so that you can verify it."""
        package = tmp_path / "shop"
        package.mkdir()
        (package / "__init__.py").touch()
        (package / "stock.py").write_text(
            "import httpx\n\ndef in_stock(order):\n    return load(order) > 0\n\n"
            "def load(order):\n    return httpx.get(order.url).json()\n"
        )
        (package / "orders.py").write_text(
            "from .stock import in_stock\n\nok = bool(in_stock(order) and order.paid)\n"
        )
        (finding,) = find([tmp_path]).items
        assert finding.verdict is Verdict.LOOK
        assert finding.parts[0].guess.reason == "network, httpx.get, in load (stock.py:6)"

    def test_follows_methods_recursion_and_caches(self, tmp_path: Path) -> None:
        """A method can call itself, and a cache is only slow the first time."""
        findings = scan(
            tmp_path,
            """
            from functools import cache

            class Shop:
                def is_open(self):
                    return self.is_open() or self.ask()

                def ask(self):
                    return self.client.get("/open")

                def can_sell(self, item):
                    return self.is_open() and item.price > 0

            @cache
            def flag():
                return client.get("/flag")

            if flag() and shop.price > 0:
                pass
            """,
        )
        verdicts = {finding.where: finding.verdict for finding in findings}
        assert verdicts["Shop.can_sell"] is Verdict.LOOK
        assert verdicts["top of the file"] is Verdict.UNCLEAR

    def test_takes_your_word_for_a_slow_function(self, tmp_path: Path) -> None:
        """You know things about your code that can't be seen in it."""
        code = "if in_stock(order) and order.paid: pass"
        assert scan_one(tmp_path, code).verdict is Verdict.UNCLEAR
        assert scan_one(tmp_path, code, "in_stock").verdict is Verdict.LOOK


class TestCommand:
    """`python -m anyall find` prints what was found."""

    def test_hides_what_is_not_worth_a_look(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The report is short, and says which options show the rest."""
        (tmp_path / "broken.py").write_text("def (")
        hidden = tmp_path / ".venv"
        hidden.mkdir()
        (hidden / "library.py").write_text("ok = is_a(x) and is_b(x)")
        (tmp_path / "code.py").write_text("if a(x) and b(x): pass")

        main(["find", str(tmp_path)])
        output = capsys.readouterr().out
        assert "1 unclear  (show with --unclear)" in output
        assert "Name it with --slow: a, b" in output
        assert "could not read 1 files" in output

        main(["find", str(tmp_path), "--unclear", "--leave", "--tests"])
        output = capsys.readouterr().out
        assert "code.py:1  top of the file, `and`" in output
        assert "show with" not in output

    def test_prints_json(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        """Everything is in there, for programs that read it."""
        (tmp_path / "broken.py").write_text("def (")
        (tmp_path / "test_code.py").write_text(
            "async def f(x):\n    return bool(await a(x) and x.b)\n\n"
            "def test_f():\n    assert a\n    assert b\n    assert c\n"
        )
        main(["find", str(tmp_path), "--json"])
        data = json.loads(capsys.readouterr().out)
        assert list(data) == ["kind", "counts", "findings", "unread"]
        assert data["counts"] == {"look": 1, "unclear": 0, "leave": 0, "test": 1}
        look, asserts = data["findings"]
        assert look == {
            "path": str(tmp_path / "test_code.py"),
            "line": 2,
            "where": "f",
            "shape": "and",
            "verdict": "look",
            "reason": "a slow check runs before one that could go first",
            "checks": [
                {"code": "await a(x)", "speed": "slow", "reason": "await a(x)"},
                {"code": "x.b", "speed": "cheap", "reason": None},
            ],
            "notes": [{"kind": "await", "text": "uses await, so it needs `aio.checks`"}],
        }
        assert asserts["shape"] == "asserts_in_a_row"
        assert {check["speed"] for check in asserts["checks"]} == {None}
        assert data["unread"][0]["path"] == str(tmp_path / "broken.py")

    def test_refuses_a_path_that_does_not_exist(self, tmp_path: Path) -> None:
        """A typing mistake should not look like code without checks."""
        with pytest.raises(SystemExit):
            main(["find", str(tmp_path / "missing")])

    def test_shows_what_needs_care(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The notes say what to look at before you move a check."""
        (tmp_path / "code.py").write_text("if db.get(x) and is_paid(y): pass", encoding="utf-8")
        main(["find", str(tmp_path)])
        output = capsys.readouterr().out
        assert "  note: has 3 inputs to combine: db, x, y" in output
        assert "put the faster check first by hand" in output

    def test_reads_a_file_once(self, tmp_path: Path) -> None:
        """A path can be named twice, as itself and as a part of a folder."""
        file = tmp_path / "code.py"
        file.write_text("ok = is_a(x) and is_b(x)", encoding="utf-8")
        found = find([file, tmp_path, file])
        assert len(found.items) == 1
        assert "1 unclear" in str(found)

    def test_runs_as_a_module(self, tmp_path: Path) -> None:
        """This is how people start it, in a process of its own."""
        (tmp_path / "code.py").write_text("ok = is_a(x) and is_b(x)", encoding="utf-8")
        command = [sys.executable, "-m", "anyall", "find", "."]
        done = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True, check=True)
        assert "1 unclear" in done.stdout
        assert done.stderr == ""
