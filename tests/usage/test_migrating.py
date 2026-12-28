import asyncio
import sqlite3
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from predicate_profiler.__main__ import main

HERE = Path(__file__).parent


def test_find_checks(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(HERE)
    main(["find", "shop_before.py"])
    assert capsys.readouterr().out == (HERE / "shop_report.txt").read_text(encoding="utf-8")


def address_exists(order: dict[str, Any]) -> bool:
    return bool(order["postcode"] != 0)


def in_stock(order: dict[str, Any]) -> bool:
    return bool(order["amount"] < 3)


def can_ship(order: dict[str, Any]) -> bool:
    return address_exists(order) and in_stock(order) and bool(order["paid"])


def test_move_early_returns_into_checks() -> None:
    # --8<-- [start:after]
    from predicate_profiler import checks

    def is_paid(order: dict[str, Any]) -> bool:
        return bool(order["paid"])

    # The same order as before. address_exists and in_stock did not change.
    shipping_checks = checks(address_exists, in_stock, is_paid, name="shipping_checks")

    def can_ship_now(order: dict[str, Any]) -> bool:
        return all(shipping_checks(order))

    # --8<-- [end:after]

    sample_orders = [
        {"postcode": n % 5, "amount": n % 4, "paid": n % 2 == 0, "item": "book"} for n in range(40)
    ]

    # --8<-- [start:same]
    for order in sample_orders:
        assert can_ship_now(order) == can_ship(order), shipping_checks(order).explain()
    # --8<-- [end:same]


def test_a_better_order_by_hand() -> None:
    # --8<-- [start:by-hand]
    def can_ship_before(order: dict[str, Any]) -> bool:
        return address_exists(order) and bool(order["paid"])  # always calls a service

    def can_ship_after(order: dict[str, Any]) -> bool:
        return bool(order["paid"]) and address_exists(order)  # only for paid orders

    # --8<-- [end:by-hand]
    for order in ({"postcode": p, "paid": paid} for p in (0, 1) for paid in (True, False)):
        assert can_ship_before(order) == can_ship_after(order)


def test_do_not_build_a_list_first() -> None:
    from predicate_profiler import checks

    order = {"postcode": 0, "amount": 1}
    shipping_checks = checks(address_exists, in_stock)

    # --8<-- [start:list]
    before = all([address_exists(order), in_stock(order)])  # always runs both
    after = all(shipping_checks(order))  # stops at the first failure
    # --8<-- [end:list]
    assert before == after


def test_several_inputs() -> None:
    # --8<-- [start:inputs]
    from predicate_profiler import checks

    class Edit(NamedTuple):
        user: str
        page: dict[str, Any]
        db: sqlite3.Connection

    def is_unlocked(edit: Edit) -> bool:
        return not edit.page["locked"]

    def is_editor(edit: Edit) -> bool:
        query = "SELECT 1 FROM editors WHERE name = ?"
        return edit.db.execute(query, [edit.user]).fetchone() is not None

    edit_checks = checks(is_unlocked, is_editor)

    def can_edit(user: str, page: dict[str, Any], db: sqlite3.Connection) -> bool:
        return all(edit_checks(Edit(user, page, db)))

    # --8<-- [end:inputs]

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE editors (name TEXT)")
    db.execute("INSERT INTO editors VALUES ('ada')")
    assert can_edit("ada", {"locked": False}, db)
    assert not can_edit("bob", {"locked": False}, db)
    db.close()


def test_checks_that_use_await() -> None:
    from predicate_profiler import async_all, async_checks

    async def has_account(user: str) -> bool:
        return user != "guest"

    async def has_paid(user: str) -> bool:
        return user == "ada"

    # --8<-- [start:async]
    async def can_download_before(user: str) -> bool:
        return await has_account(user) and await has_paid(user)

    download_checks = async_checks(has_account, has_paid)

    async def can_download(user: str) -> bool:
        return await async_all(download_checks(user))

    # --8<-- [end:async]

    async def compare() -> None:
        for user in ("ada", "bob", "guest"):
            assert await can_download(user) == await can_download_before(user)

    asyncio.run(compare())


def test_keep_a_message_per_check() -> None:
    from predicate_profiler import checks

    order = {"postcode": 1234, "amount": 9}

    # --8<-- [start:messages]
    shipping_checks = checks(address_exists, in_stock)
    messages = {"address_exists": "Unknown address", "in_stock": "Out of stock"}

    def first_problem(order: dict[str, Any]) -> str | None:
        for check, passed in zip(shipping_checks.parts, shipping_checks(order), strict=True):
            if not passed:
                return messages[check.__name__]
        return None

    def all_problems(order: dict[str, Any]) -> list[str]:
        return [messages[name] for name in shipping_checks(order).explain().failed]

    # --8<-- [end:messages]
    assert first_problem(order) == "Out of stock"
    assert first_problem({"postcode": 1234, "amount": 1}) is None
    assert all_problems({"postcode": 0, "amount": 9}) == ["Unknown address", "Out of stock"]
