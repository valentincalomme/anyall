"""Finding checks in existing code."""

import textwrap
from pathlib import Path

import pytest

from predicate_profiler.__main__ import main
from predicate_profiler._find import Finding, Verdict, find


def scan(folder: Path, code: str, *slow: str) -> list[Finding]:
    file = folder / "code.py"
    file.write_text(textwrap.dedent(code), encoding="utf-8")
    findings, unread = find([file], slow)
    assert not unread
    return findings


def scan_one(folder: Path, code: str, *slow: str) -> Finding:
    (finding,) = scan(folder, code, *slow)
    return finding


@pytest.mark.parametrize(
    ("condition", "verdict"),
    [
        ("requests.get(url).ok and url.startswith('https')", Verdict.MEASURE),
        ("url.startswith('https') and requests.get(url).ok", Verdict.LEAVE),
        ("url.startswith('https') and len(url) < 80", Verdict.LEAVE),
        ("known(url) and allowed(url)", Verdict.UNCLEAR),
        ("url and known(url)", Verdict.LEAVE),
        ("(page := requests.get(url)) and page.ok", Verdict.LEAVE),
        ("requests.get(url).ok and db.save(url)", Verdict.LEAVE),
        ("not (requests.get(url).ok or url == 'x')", Verdict.MEASURE),
        ("all([url.startswith('https'), requests.get(url).ok])", Verdict.MEASURE),
        ("requests.Request(url) and known(url)", Verdict.UNCLEAR),
    ],
)
def test_verdicts(tmp_path: Path, condition: str, verdict: Verdict) -> None:
    code = f"import requests\nif {condition}:\n    pass\n"
    assert scan_one(tmp_path, code).verdict is verdict


@pytest.mark.parametrize(
    "code",
    [
        "name = given(x) or default(x)",  # a value with a fallback, not a check
        "if a > 1 and b > 2: pass",  # nothing is called
        "ok = all(is_valid(item) for item in items)",  # one check over many items
        "if is_valid(x): pass",  # a single check
    ],
)
def test_what_is_not_found(tmp_path: Path, code: str) -> None:
    assert scan(tmp_path, code) == []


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
def test_where_checks_are_found(tmp_path: Path, code: str) -> None:
    assert len(scan_one(tmp_path, code).parts) == 2


def test_a_list_of_checks_from_elsewhere(tmp_path: Path) -> None:
    finding = scan_one(tmp_path, "def f(x, rules):\n    return all(rule(x) for rule in rules)")
    assert finding.verdict is Verdict.UNCLEAR


def test_early_returns(tmp_path: Path) -> None:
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
    assert finding.verdict is Verdict.MEASURE
    assert "has 2 inputs to combine: db, order" in finding.notes


def test_filters_in_a_loop(tmp_path: Path) -> None:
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
    assert finding.verdict is Verdict.MEASURE


def test_later_checks_that_need_the_loaded_row(tmp_path: Path) -> None:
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
    assert "the exits differ, so the order decides which one is used" in finding.notes


def test_looks_inside_functions_in_other_files(tmp_path: Path) -> None:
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
    findings, _ = find([tmp_path])
    (finding,) = findings
    assert finding.verdict is Verdict.MEASURE
    assert finding.parts[0].guess.reason == "network, httpx.get, in load (stock.py:6)"


def test_methods_recursion_and_caches(tmp_path: Path) -> None:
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
    assert verdicts["Shop.can_sell"] is Verdict.MEASURE
    assert verdicts["top of the file"] is Verdict.UNCLEAR


def test_name_a_slow_function(tmp_path: Path) -> None:
    code = "if in_stock(order) and order.paid: pass"
    assert scan_one(tmp_path, code).verdict is Verdict.UNCLEAR
    assert scan_one(tmp_path, code, "in_stock").verdict is Verdict.MEASURE


def test_await_is_slow_and_noted(tmp_path: Path) -> None:
    code = "async def f(x):\n    if await allowed(x) and x.active:\n        pass"
    finding = scan_one(tmp_path, code)
    assert finding.verdict is Verdict.MEASURE
    assert "uses await, so it needs `async_checks`" in finding.notes


def test_asserts_in_a_row(tmp_path: Path) -> None:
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


def test_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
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


def test_unknown_path(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["find", str(tmp_path / "missing")])
