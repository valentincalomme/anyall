"""Common patterns, each as a small example of its own."""

import json
import sqlite3
from collections.abc import Callable
from typing import Any

import pytest


def test_a_message_per_check() -> None:
    """People need to read what is wrong in their own words."""
    # --8<-- [start:messages]
    from anyall import checks

    def address_exists(order: dict[str, int]) -> bool:
        return order["postcode"] != 0

    def in_stock(order: dict[str, int]) -> bool:
        return order["amount"] < 3

    valid = checks(address_exists, in_stock)
    messages = {"address_exists": "Unknown address", "in_stock": "Out of stock"}

    def first(order: dict[str, int]) -> str | None:
        for check, passed in zip(valid.parts, valid(order), strict=True):
            if not passed:
                return messages[check.__name__]
        return None

    def problems(order: dict[str, int]) -> list[str]:
        return [messages[name] for name in valid(order).explain().failed]

    # --8<-- [end:messages]
    assert first({"postcode": 1234, "amount": 9}) == "Out of stock"
    assert first({"postcode": 1234, "amount": 1}) is None
    assert problems({"postcode": 0, "amount": 9}) == ["Unknown address", "Out of stock"]


def test_several_inputs() -> None:
    """A check takes one input, so several go together in one."""
    # --8<-- [start:inputs]
    from typing import NamedTuple

    from anyall import checks

    class Edit(NamedTuple):
        user: str
        page: dict[str, Any]
        db: sqlite3.Connection

    def is_unlocked(edit: Edit) -> bool:
        return not edit.page["locked"]

    def is_editor(edit: Edit) -> bool:
        query = "SELECT 1 FROM editors WHERE name = ?"
        return edit.db.execute(query, [edit.user]).fetchone() is not None

    allowed = checks(is_unlocked, is_editor)

    def edit(user: str, page: dict[str, Any], db: sqlite3.Connection) -> bool:
        return all(allowed(Edit(user, page, db)))

    # --8<-- [end:inputs]

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE editors (name TEXT)")
    db.execute("INSERT INTO editors VALUES ('ada')")
    assert edit("ada", {"locked": False}, db)
    assert not edit("bob", {"locked": False}, db)
    db.close()


def test_one_of_several() -> None:
    """One of several ways to pass is enough."""
    # --8<-- [start:nested]
    from anyall import checks, some

    def is_active(user: dict[str, bool]) -> bool:
        return user["active"]

    def is_owner(user: dict[str, bool]) -> bool:
        return user["owner"]

    def is_admin(user: dict[str, bool]) -> bool:
        return user["admin"]

    allowed = checks(is_active, some(is_owner, is_admin, name="has_role"))

    assert all(allowed({"active": True, "owner": False, "admin": True}))
    # --8<-- [end:nested]


def test_checks_with_a_setting() -> None:
    """A function can make a check for each setting."""
    # --8<-- [start:setting]
    from anyall import checks

    def shorter(limit: int) -> Callable[[str], bool]:
        def run(text: str) -> bool:
            return len(text) < limit

        run.__name__ = f"shorter_than_{limit}"  # the name in reports
        return run

    title = checks(str.strip, shorter(60))
    body = checks(str.strip, shorter(5000))
    # --8<-- [end:setting]
    assert title("x" * 80).explain().failed == ["shorter_than_60"]
    assert all(body("x" * 80))
    assert title("  ").explain().failed == ["strip"]


def test_filter_a_list() -> None:
    """Checks can filter a list, and count why items were left out."""
    from anyall import checks

    def is_long(text: str) -> bool:
        return len(text) > 10

    def is_calm(text: str) -> bool:
        return "!" not in text

    valid = checks(is_long, is_calm)
    texts = ["short", "a longer text", "a longer text!", "hi!"]

    # --8<-- [start:filter]
    kept = [text for text in texts if all(valid(text))]
    # --8<-- [end:filter]
    assert kept == ["a longer text"]

    # --8<-- [start:count]
    from collections import Counter

    reasons = Counter(name for text in texts for name in valid(text).explain().failed)
    print(reasons.most_common())
    # --8<-- [end:count]
    assert reasons == {"is_long": 2, "is_calm": 2}


def test_show_everything_in_a_test() -> None:
    """A test with many asserts hides what comes after the first failure."""
    page = {"title": "Home", "status": 200, "links": 3}

    # --8<-- [start:assert]
    from anyall import checks

    def was_found(page: dict[str, Any]) -> bool:
        return page["status"] == 200

    def has_title(page: dict[str, Any]) -> bool:
        return page["title"] != ""

    def has_links(page: dict[str, Any]) -> bool:
        return page["links"] > 0

    page_checks = checks(was_found, has_title, has_links)

    results = page_checks(page)
    assert all(results), results.explain()
    # --8<-- [end:assert]


def test_an_error_counts_as_failed() -> None:
    """An error can mean no, if you decide that in the check itself."""
    # --8<-- [start:errors]
    from functools import wraps

    from anyall import checks

    def fails(*errors: type[Exception]) -> Callable[..., Any]:
        def decorate(function: Callable[[Any], bool]) -> Callable[[Any], bool]:
            @wraps(function)
            def run(item: Any) -> bool:
                try:
                    return function(item)
                except errors:
                    return False

            return run

        return decorate

    @fails(TimeoutError)
    def reachable(address: str) -> bool:
        if address.endswith(".slow"):
            raise TimeoutError
        return True

    # --8<-- [end:errors]
    assert not all(checks(reachable)("example.slow"))
    assert all(checks(reachable)("example.com"))


def test_share_work() -> None:
    """Checks that need the same work do it once."""
    # --8<-- [start:shared]
    from functools import cached_property

    from anyall import checks

    class Page:
        def __init__(self, text: str) -> None:
            self.text = text

        @cached_property
        def words(self) -> list[str]:  # split once, by the first check that needs it
            return self.text.split()

    def is_long(page: Page) -> bool:
        return len(page.words) > 50

    def is_varied(page: Page) -> bool:
        return len(set(page.words)) > len(page.words) / 2

    kept = checks(is_long, is_varied)
    assert not all(kept(Page("the same words " * 40)))
    # --8<-- [end:shared]


def test_log_a_rejection(caplog: pytest.LogCaptureFixture) -> None:
    """The log says why something was refused."""
    from anyall import checks

    def is_paid(order: dict[str, int]) -> bool:
        return order["paid"] == 1

    valid = checks(is_paid, name="valid")
    order = {"id": 7, "paid": 0}

    # --8<-- [start:log]
    import logging

    results = valid(order)
    if not all(results):
        logging.warning("order %s rejected: %s", order["id"], results.explain().json())
    # --8<-- [end:log]
    [record] = caplog.records
    assert json.loads(record.getMessage().split("rejected: ")[1])["failed"] == ["is_paid"]


def test_keep_the_results_for_later() -> None:
    """The results of today can answer a question of next month."""
    from anyall import checks

    calls = []

    def first(x: int) -> bool:
        calls.append("first")
        return False

    def second(x: int) -> bool:
        calls.append("second")
        return True

    valid = checks(first, second)
    details = True

    # --8<-- [start:later]
    results = valid(5)
    accepted = all(results)  # stops at the first failure
    if not accepted and details:
        print(results.explain())  # adds only the checks that did not run yet
    # --8<-- [end:later]
    assert calls == ["first", "second"]
