"""Finding checks in existing code, and moving them without changing what they do."""

import asyncio
from pathlib import Path
from typing import Any

import pytest

from anyall.__main__ import main

HERE = Path(__file__).parent


def test_find_checks(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """The page shows what the command prints."""
    monkeypatch.chdir(HERE)
    main(["find", "shop_before.py"])
    assert capsys.readouterr().out == (HERE / "shop_report.txt").read_text(encoding="utf-8")


def address_exists(order: dict[str, Any]) -> bool:
    """Stand in for a service that looks up addresses."""
    return bool(order["postcode"] != 0)


def in_stock(order: dict[str, Any]) -> bool:
    """Stand in for a query in the warehouse."""
    return bool(order["amount"] < 3)


def can_ship(order: dict[str, Any]) -> bool:
    """Decide with plain Python, as before the move."""
    return address_exists(order) and in_stock(order) and bool(order["paid"])


def test_move_early_returns_into_checks() -> None:
    """The new version is compared with the old one on a number of orders."""
    # --8<-- [start:after]
    from anyall import checks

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
    """Without this package, putting the quick check first already helps."""

    # --8<-- [start:by-hand]
    def can_ship_before(order: dict[str, Any]) -> bool:
        return address_exists(order) and bool(order["paid"])  # always calls a service

    def can_ship_after(order: dict[str, Any]) -> bool:
        return bool(order["paid"]) and address_exists(order)  # only for paid orders

    # --8<-- [end:by-hand]
    for order in ({"postcode": p, "paid": paid} for p in (0, 1) for paid in (True, False)):
        assert can_ship_before(order) == can_ship_after(order)


def test_do_not_build_a_list_first() -> None:
    """A list runs every check before `all` sees the first result."""
    from anyall import checks

    order = {"postcode": 0, "amount": 1}
    shipping_checks = checks(address_exists, in_stock)

    # --8<-- [start:list]
    before = all([address_exists(order), in_stock(order)])  # always runs both
    after = all(shipping_checks(order))  # stops at the first failure
    # --8<-- [end:list]
    assert before == after


def test_checks_that_use_await() -> None:
    """Checks with await move in the same way."""
    from anyall import aio

    async def has_account(user: str) -> bool:
        return user != "guest"

    async def has_paid(user: str) -> bool:
        return user == "ada"

    # --8<-- [start:async]
    async def can_download_before(user: str) -> bool:
        return await has_account(user) and await has_paid(user)

    download_checks = aio.checks(has_account, has_paid)

    async def can_download(user: str) -> bool:
        return await aio.all(download_checks(user))

    # --8<-- [end:async]

    async def compare() -> None:
        for user in ("ada", "bob", "guest"):
            assert await can_download(user) == await can_download_before(user)

    asyncio.run(compare())
